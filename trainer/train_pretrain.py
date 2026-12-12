import os
import sys

__package__ = "trainer"
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

import datasets  # noqa: F401  # Windows pyarrow/torch DLL conflict workaround (issue #771)
import argparse
import json
import time
import warnings
import torch
import torch.distributed as dist
from contextlib import nullcontext
from torch import optim, nn
from torch.nn.parallel import DistributedDataParallel
from torch.utils.data import DataLoader, DistributedSampler
from model.model_sapling import SaplingConfig
from dataset.lm_dataset import make_pretrain_dataset
from trainer.trainer_utils import get_lr, Logger, is_main_process, lm_checkpoint, init_distributed_mode, setup_seed, init_model, SkipBatchSampler, resolve_dtype

warnings.filterwarnings('ignore')


SCRIPT_START = time.time()


def time_is_up():
    # True once --time_limit_hours has passed. All ranks agree (max over ranks), so they stop at the same step.
    if args.time_limit_hours <= 0:
        return False
    flag = torch.tensor([float(time.time() - SCRIPT_START > args.time_limit_hours * 3600)], device=args.device)
    if dist.is_initialized():
        dist.all_reduce(flag, op=dist.ReduceOp.MAX)
    return bool(flag.item())


def save_checkpoint(epoch, step, iters, wandb=None):
    # Rank 0 only: weights to save_dir, full resume state to ../checkpoints, progress to ../checkpoints/<weight>_<hidden>_progress.json
    if not is_main_process():
        return
    model.eval()
    moe_suffix = '_moe' if lm_config.use_moe else ''
    ckp = f'{args.save_dir}/{args.save_weight}_{lm_config.hidden_size}{moe_suffix}.pth'
    raw_model = model.module if isinstance(model, DistributedDataParallel) else model
    raw_model = getattr(raw_model, '_orig_mod', raw_model)
    state_dict = raw_model.state_dict()
    torch.save({k: v.half().cpu() for k, v in state_dict.items()}, ckp + '.tmp')
    os.replace(ckp + '.tmp', ckp)
    lm_checkpoint(lm_config, weight=args.save_weight, model=model, optimizer=optimizer, scaler=scaler, epoch=epoch, step=step, wandb=wandb, save_dir='../checkpoints')
    world = dist.get_world_size() if dist.is_initialized() else 1
    progress = {
        "epoch": epoch, "epochs": args.epochs, "step": step, "steps_in_epoch": iters,
        "finished": epoch == args.epochs - 1 and step == iters,
        "done_share": round((epoch * iters + step) / (args.epochs * iters), 4),
        "tokens_seen": (epoch * iters + step) * args.batch_size * world * args.max_seq_len,
        "world_size": world, "batch_size": args.batch_size, "accumulation_steps": args.accumulation_steps,
        "max_seq_len": args.max_seq_len, "hidden_size": lm_config.hidden_size, "num_hidden_layers": lm_config.num_hidden_layers,
        "saved_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    with open(f'../checkpoints/{args.save_weight}_{lm_config.hidden_size}{moe_suffix}_progress.json', 'w') as f:
        json.dump(progress, f, indent=2)
    model.train()
    del state_dict


def train_epoch(epoch, loader, iters, start_step=0, wandb=None):
    # Returns True if training stopped early because of --time_limit_hours.
    start_time = time.time()
    for step, (input_ids, labels) in enumerate(loader, start=start_step + 1):
        input_ids = input_ids.to(args.device)
        labels = labels.to(args.device)
        lr = get_lr(epoch * iters + step, args.epochs * iters, args.learning_rate, args.warmup_ratio)
        for param_group in optimizer.param_groups:
            param_group['lr'] = lr

        with autocast_ctx:
            res = model(input_ids, labels=labels)
            loss = res.loss + res.aux_loss
            loss = loss / args.accumulation_steps

        scaler.scale(loss).backward()

        boundary = step % args.accumulation_steps == 0 or step == iters
        if boundary:
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), args.grad_clip)

            scaler.step(optimizer)
            scaler.update()

            optimizer.zero_grad(set_to_none=True)

        if step % args.log_interval == 0 or step == iters:
            spend_time = time.time() - start_time
            current_loss = loss.item() * args.accumulation_steps
            current_aux_loss = res.aux_loss.item() if res.aux_loss is not None else 0.0
            current_logits_loss = current_loss - current_aux_loss
            current_lr = optimizer.param_groups[-1]['lr']
            eta_min = spend_time / max(step - start_step, 1) * (iters - step) // 60
            Logger(f'Epoch:[{epoch + 1}/{args.epochs}]({step}/{iters}), loss: {current_loss:.4f}, logits_loss: {current_logits_loss:.4f}, aux_loss: {current_aux_loss:.4f}, lr: {current_lr:.8f}, epoch_time: {eta_min:.1f}min')
            if wandb: wandb.log({"loss": current_loss, "logits_loss": current_logits_loss, "aux_loss": current_aux_loss, "learning_rate": current_lr, "epoch_time": eta_min})

        saved = False
        if step % args.save_interval == 0 or step == iters:
            save_checkpoint(epoch, step, iters, wandb)
            saved = True

        del input_ids, labels, res, loss

        if boundary and step < iters and time_is_up():
            Logger(f'Time limit of {args.time_limit_hours}h reached at step {step}/{iters}: saving and stopping. Run again with --from_resume 1 to continue.')
            if not saved:
                save_checkpoint(epoch, step, iters, wandb)
            return True
    return False


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Sapling Pretraining")
    parser.add_argument("--save_dir", type=str, default="../out", help="Model save directory")
    parser.add_argument('--save_weight', default='pretrain', type=str, help="Prefix for saved weights")
    parser.add_argument("--epochs", type=int, default=2, help="Number of epochs")
    parser.add_argument("--batch_size", type=int, default=32, help="batch size")
    parser.add_argument("--learning_rate", type=float, default=5e-4, help="Initial learning rate")
    parser.add_argument("--warmup_ratio", type=float, default=0.0, help="Share of total steps used for linear warmup, 0 = off")
    parser.add_argument("--device", type=str, default="cuda:0" if torch.cuda.is_available() else "cpu", help="Training device")
    parser.add_argument("--dtype", type=str, default="bfloat16", help="Mixed precision type")
    parser.add_argument("--num_workers", type=int, default=0 if os.name == 'nt' else 8, help="Number of data loader workers")
    parser.add_argument("--accumulation_steps", type=int, default=8, help="Gradient accumulation steps")
    parser.add_argument("--grad_clip", type=float, default=1.0, help="Gradient clipping threshold")
    parser.add_argument("--log_interval", type=int, default=100, help="Logging interval")
    parser.add_argument("--save_interval", type=int, default=1000, help="Checkpoint save interval")
    parser.add_argument('--hidden_size', default=768, type=int, help="Hidden size")
    parser.add_argument('--num_hidden_layers', default=12, type=int, help="Number of hidden layers")
    parser.add_argument('--max_seq_len', default=340, type=int, help="Max training sequence length in tokens (English ~4 chars/token, Sinhala ~3.5)")
    parser.add_argument('--use_moe', default=0, type=int, choices=[0, 1], help="Use MoE architecture (0 = no, 1 = yes)")
    parser.add_argument('--seed', default=42, type=int, help="Random seed (under DDP each rank uses seed+rank, each epoch seed+epoch)")
    parser.add_argument("--data_path", type=str, default="../dataset/pretrain_t2t_mini.jsonl", help="Pretraining data: a folder of *_train.bin files (from kaggle/02_data.ipynb), a .bin file, or a .jsonl file")
    parser.add_argument('--from_weight', default='none', type=str, help="Weights to train from; none = start from scratch")
    parser.add_argument('--from_resume', default=0, type=int, choices=[0, 1], help="Auto-detect and resume training (0 = no, 1 = yes)")
    parser.add_argument("--use_wandb", action="store_true", help="Use wandb")
    parser.add_argument("--wandb_project", type=str, default="Sapling-Pretrain", help="wandb project name")
    parser.add_argument("--time_limit_hours", type=float, default=0, help="Save and stop cleanly after this many hours (e.g. 11 on Kaggle), 0 = no limit. Continue later with --from_resume 1")
    parser.add_argument("--use_compile", default=0, type=int, choices=[0, 1], help="Speed up with torch.compile (0 = no, 1 = yes)")
    args = parser.parse_args()

    # ========== 1. Set up environment and random seed ==========
    local_rank = init_distributed_mode()
    if dist.is_initialized(): args.device = f"cuda:{local_rank}" if torch.cuda.is_available() else "cpu"
    setup_seed(args.seed + (dist.get_rank() if dist.is_initialized() else 0))
    
    # ========== 2. Set up folders and model config, check for a checkpoint ==========
    os.makedirs(args.save_dir, exist_ok=True)
    lm_config = SaplingConfig(hidden_size=args.hidden_size, num_hidden_layers=args.num_hidden_layers, use_moe=bool(args.use_moe))
    ckp_data = lm_checkpoint(lm_config, weight=args.save_weight, save_dir='../checkpoints') if args.from_resume==1 else None
    
    # ========== 3. Set up mixed precision ==========
    device_type = "cuda" if torch.device(args.device).type == "cuda" else "cpu"
    args.dtype = resolve_dtype(args.dtype, args.device)
    dtype = torch.bfloat16 if args.dtype == "bfloat16" else torch.float16
    autocast_ctx = nullcontext() if device_type == "cpu" else torch.cuda.amp.autocast(dtype=dtype)
    
    # ========== 4. Set up wandb ==========
    wandb = None
    if args.use_wandb and is_main_process():
        import swanlab as wandb
        wandb_id = ckp_data.get('wandb_id') if ckp_data else None
        resume = 'must' if wandb_id else None
        wandb_run_name = f"Sapling-Pretrain-Epoch-{args.epochs}-BatchSize-{args.batch_size}-LearningRate-{args.learning_rate}"
        wandb.init(project=args.wandb_project, name=wandb_run_name, id=wandb_id, resume=resume)
    
    # ========== 5. Define model, data and optimizer ==========
    model, tokenizer = init_model(lm_config, args.from_weight, device=args.device)
    train_ds = make_pretrain_dataset(args.data_path, tokenizer, max_length=args.max_seq_len)
    Logger(f"Training data: {type(train_ds).__name__}, {len(train_ds):,} samples of {args.max_seq_len} tokens")
    train_sampler = DistributedSampler(train_ds) if dist.is_initialized() else None
    scaler = torch.cuda.amp.GradScaler(enabled=(args.dtype == 'float16'))
    optimizer = optim.AdamW(model.parameters(), lr=args.learning_rate)
    
    # ========== 6. Restore state from checkpoint ==========
    start_epoch, start_step = 0, 0
    if ckp_data:
        model.load_state_dict(ckp_data['model'])
        optimizer.load_state_dict(ckp_data['optimizer'])
        if ckp_data.get('scaler'): scaler.load_state_dict(ckp_data['scaler'])
        start_epoch = ckp_data['epoch']
        start_step = ckp_data.get('step', 0)
    
    # ========== 7. Compile and wrap for distributed training ==========
    if args.use_compile == 1:
        model = torch.compile(model)
        Logger('torch.compile enabled')
    if dist.is_initialized():
        model = DistributedDataParallel(model, device_ids=[local_rank] if torch.cuda.is_available() else None)
    
    # ========== 8. Start training ==========
    for epoch in range(start_epoch, args.epochs):
        train_sampler and train_sampler.set_epoch(epoch)
        setup_seed(args.seed + epoch); indices = torch.randperm(len(train_ds)).tolist()
        skip = start_step if (epoch == start_epoch and start_step > 0) else 0
        batch_sampler = SkipBatchSampler(train_sampler or indices, args.batch_size, skip)
        loader = DataLoader(train_ds, batch_sampler=batch_sampler, num_workers=args.num_workers, pin_memory=True)
        if skip > 0: 
            Logger(f'Epoch [{epoch + 1}/{args.epochs}]: skipping the first {start_step} steps, starting from step {start_step + 1}')
            stopped = train_epoch(epoch, loader, len(loader) + skip, start_step, wandb)
        else:
            stopped = train_epoch(epoch, loader, len(loader), 0, wandb)
        if stopped:
            break
    else:
        Logger('Training finished: all epochs done.')
    
    # ========== 9. Clean up distributed processes ==========
    if dist.is_initialized():
        dist.barrier()
        dist.destroy_process_group()