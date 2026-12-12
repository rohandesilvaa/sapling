# Sapling tokenizer: byte-level BPE for English + Sinhala.
# Based on MiniMind's train_tokenizer.py (Apache-2.0). Sapling changes:
#   1. A Sinhala-aware split rule: the default ByteLevel regex splits Sinhala vowel signs
#      (ි ා ් ු ...) and the zero-width joiner away from their letters, so Sinhala could never
#      get more than ~1.5 chars/token. Keeping letters + marks together gives ~3.6-3.8.
#   2. 24k vocab (MiniMind: 6.4k) and several input files, so English and Sinhala can be mixed.
# Train the tokenizer once and keep it fixed: every Sapling model size (100M, 300M, 1B...) shares it.
import os
import json
import argparse
from tokenizers import decoders, models, normalizers, pre_tokenizers, trainers, Tokenizer, Regex

TOKENIZER_DIR = '../model/'
VOCAB_SIZE = 24000
SPECIAL_TOKENS_NUM = 36
MAX_LINES = 0  # 0 = read every line; a positive number takes only the first N lines of each file

# GPT-2 style split, but \p{M} (combining marks) and ZWNJ/ZWJ stay inside words, so
# "පිහිටි" or "ශ්‍රී" is one pre-token instead of being cut at every vowel sign.
SPLIT_PATTERN = r"""'(?:[sdmt]|ll|ve|re)| ?[\p{L}\p{M}‌‍]+| ?\p{N}+| ?[^\s\p{L}\p{M}\p{N}‌‍]+|\s+(?!\S)|\s+"""


def build_pre_tokenizer():
    return pre_tokenizers.Sequence([
        pre_tokenizers.Split(Regex(SPLIT_PATTERN), behavior="isolated"),
        pre_tokenizers.ByteLevel(add_prefix_space=False, use_regex=False),
    ])


ZWJ = "‍"


def build_normalizer():
    # Sinhala web text writes yansaya/rakaransaya both with and without the zero-width joiner
    # (ශ්‍රී vs ශ්රී). Most of the training text has no ZWJ, so it is removed on input:
    # both spellings then become the same tokens instead of ZWJ falling apart into raw bytes.
    return normalizers.Replace(ZWJ, "")


def build_decoder():
    # Put the ZWJ back for display, so ්ර / ්ය render as rakaransaya / yansaya (ශ්‍රී, අධ්‍යාපනය).
    return decoders.Sequence([
        decoders.ByteLevel(),
        decoders.Replace("්ර", "්" + ZWJ + "ර"),
        decoders.Replace("්ය", "්" + ZWJ + "ය"),
    ])


def get_texts_multi(data_paths, max_lines=MAX_LINES):
    """Yield texts from several jsonl files in turn (e.g. English then Sinhala)."""
    for path in data_paths:
        yield from get_texts(path, max_lines)


def get_texts(data_path, max_lines=MAX_LINES):
    """Yield training texts for BPE line by line; supports both data formats.

    Pretraining files use {"text": ...},
    SFT files use {"conversations": [{"role":..., "content":...}, ...]}.
    A file with no usable text would silently train a vocab with no merges, so it raises instead.
    """
    used = 0
    with open(data_path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            if max_lines and used >= max_lines:
                break
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue
            if 'text' in data:
                text = str(data['text'])
            else:
                contents = [item.get('content') for item in data.get('conversations', []) if item.get('content')]
                text = "\n".join(contents) if contents else ''
            if text.strip():
                used += 1
                yield text
    if used == 0:
        raise ValueError(
            f'{data_path} has no usable text: each line should be {{"text": ...}} or '
            f'{{"conversations": [{{"role":..., "content":...}}, ...]}}. '
            f'Training on it would only produce an empty vocab.'
        )

def train_tokenizer(data_paths, tokenizer_dir, vocab_size, special_tokens_num=SPECIAL_TOKENS_NUM, max_lines=MAX_LINES):
    tokenizer = Tokenizer(models.BPE())
    tokenizer.pre_tokenizer = build_pre_tokenizer()
    tokenizer.normalizer = build_normalizer()
    
    special_tokens_list = [
        "<|endoftext|>", "<|im_start|>", "<|im_end|>", 
        "<|object_ref_start|>", "<|object_ref_end|>", "<|box_start|>", "<|box_end|>", "<|quad_start|>", "<|quad_end|>", 
        "<|vision_start|>", "<|vision_end|>", "<|vision_pad|>", "<|image_pad|>", "<|video_pad|>", 
        "<|audio_start|>", "<|audio_end|>", "<|audio_pad|>", "<tts_pad>", "<tts_text_bos>", "<tts_text_eod>", "<tts_text_bos_single>"
    ]
    
    additional_tokens_list = [
        "<tool_call>", "</tool_call>",
        "<tool_response>", "</tool_response>",
        "<think>", "</think>"
    ]
    num_buffer = special_tokens_num - len(special_tokens_list + additional_tokens_list)
    buffer_tokens = [f"<|buffer{i}|>" for i in range(1, num_buffer + 1)] # reserve some token slots
    all_special_tokens = special_tokens_list + additional_tokens_list + buffer_tokens
    trainer = trainers.BpeTrainer(
        vocab_size=vocab_size,
        show_progress=True,
        initial_alphabet=pre_tokenizers.ByteLevel.alphabet(),
        special_tokens=all_special_tokens
    )
    texts = get_texts_multi(data_paths, max_lines)
    tokenizer.train_from_iterator(texts, trainer=trainer)
    tokenizer.decoder = build_decoder()
    tokenizer.add_special_tokens(special_tokens_list)

    os.makedirs(tokenizer_dir, exist_ok=True)
    tokenizer.save(os.path.join(tokenizer_dir, "tokenizer.json"))
    tokenizer.model.save(tokenizer_dir)
    tokenizer_json_path = os.path.join(tokenizer_dir, "tokenizer.json")
    with open(tokenizer_json_path, 'r', encoding='utf-8') as f:
        tokenizer_data = json.load(f)
    for token_info in tokenizer_data.get('added_tokens', []):
        if token_info['content'] not in special_tokens_list:
            token_info['special'] = False
    with open(tokenizer_json_path, 'w', encoding='utf-8') as f:
        json.dump(tokenizer_data, f, ensure_ascii=False, indent=2)
    
    added_tokens_decoder = {}
    for i, token in enumerate(all_special_tokens):
        idx = tokenizer.token_to_id(token)
        added_tokens_decoder[str(idx)] = {
            "content": token,
            "lstrip": False,
            "normalized": False,
            "rstrip": False,
            "single_word": False,
            "special": True if token in special_tokens_list else False
        }

    config = {
        "add_bos_token": False,
        "add_eos_token": False,
        "add_prefix_space": False,
        "added_tokens_decoder": added_tokens_decoder,
        "additional_special_tokens": [t for t in special_tokens_list if t not in ["<|endoftext|>"]],
        "bos_token": "<|im_start|>",
        "clean_up_tokenization_spaces": False,
        "eos_token": "<|im_end|>",
        "legacy": True,
        "model_max_length": 131072,
        "pad_token": "<|endoftext|>",
        "sp_model_kwargs": {},
        "spaces_between_special_tokens": False,
        "unk_token": "<|endoftext|>",
        "image_token": "<|image_pad|>",
        "audio_token": "<|audio_pad|>",
        "video_token": "<|video_pad|>",
        "vision_bos_token": "<|vision_start|>",
        "vision_eos_token": "<|vision_end|>",
        "audio_bos_token": "<|audio_start|>",
        "audio_eos_token": "<|audio_end|>",
        "chat_template": "{%- if tools %}\n    {{- '<|im_start|>system\\n' }}\n    {%- if messages[0].role == 'system' %}\n        {{- messages[0].content + '\\n\\n' }}\n    {%- endif %}\n    {{- \"# Tools\\n\\nYou may call one or more functions to assist with the user query.\\n\\nYou are provided with function signatures within <tools></tools> XML tags:\\n<tools>\" }}\n    {%- for tool in tools %}\n        {{- \"\\n\" }}\n        {{- tool | tojson }}\n    {%- endfor %}\n    {{- \"\\n</tools>\\n\\nFor each function call, return a json object with function name and arguments within <tool_call></tool_call> XML tags:\\n<tool_call>\\n{\\\"name\\\": <function-name>, \\\"arguments\\\": <args-json-object>}\\n</tool_call><|im_end|>\\n\" }}\n{%- else %}\n    {%- if messages[0].role == 'system' %}\n        {{- '<|im_start|>system\\n' + messages[0].content + '<|im_end|>\\n' }}\n    {%- endif %}\n{%- endif %}\n{%- set ns = namespace(multi_step_tool=true, last_query_index=messages|length - 1) %}\n{%- for message in messages[::-1] %}\n    {%- set index = (messages|length - 1) - loop.index0 %}\n    {%- if ns.multi_step_tool and message.role == \"user\" and message.content is string and not(message.content.startswith('<tool_response>') and message.content.endswith('</tool_response>')) %}\n        {%- set ns.multi_step_tool = false %}\n        {%- set ns.last_query_index = index %}\n    {%- endif %}\n{%- endfor %}\n{%- for message in messages %}\n    {%- if message.content is string %}\n        {%- set content = message.content %}\n    {%- else %}\n        {%- set content = '' %}\n    {%- endif %}\n    {%- if (message.role == \"user\") or (message.role == \"system\" and not loop.first) %}\n        {{- '<|im_start|>' + message.role + '\\n' + content + '<|im_end|>' + '\\n' }}\n    {%- elif message.role == \"assistant\" %}\n        {%- set reasoning_content = '' %}\n        {%- if message.reasoning_content is string %}\n            {%- set reasoning_content = message.reasoning_content %}\n        {%- else %}\n            {%- if '</think>' in content %}\n                {%- set reasoning_content = content.split('</think>')[0].rstrip('\\n').split('<think>')[-1].lstrip('\\n') %}\n                {%- set content = content.split('</think>')[-1].lstrip('\\n') %}\n            {%- endif %}\n        {%- endif %}\n        {%- if true %}\n            {{- '<|im_start|>' + message.role + '\\n<think>\\n' + reasoning_content.strip('\\n') + '\\n</think>\\n\\n' + content.lstrip('\\n') }}\n        {%- endif %}\n        {%- if message.tool_calls %}\n            {%- for tool_call in message.tool_calls %}\n                {%- if (loop.first and content) or (not loop.first) %}\n                    {{- '\\n' }}\n                {%- endif %}\n                {%- if tool_call.function %}\n                    {%- set tool_call = tool_call.function %}\n                {%- endif %}\n                {{- '<tool_call>\\n{\"name\": \"' }}\n                {{- tool_call.name }}\n                {{- '\", \"arguments\": ' }}\n                {%- if tool_call.arguments is string %}\n                    {{- tool_call.arguments }}\n                {%- else %}\n                    {{- tool_call.arguments | tojson }}\n                {%- endif %}\n                {{- '}\\n</tool_call>' }}\n            {%- endfor %}\n        {%- endif %}\n        {{- '<|im_end|>\\n' }}\n    {%- elif message.role == \"tool\" %}\n        {%- if loop.first or (messages[loop.index0 - 1].role != \"tool\") %}\n            {{- '<|im_start|>user' }}\n        {%- endif %}\n        {{- '\\n<tool_response>\\n' }}\n        {{- content }}\n        {{- '\\n</tool_response>' }}\n        {%- if loop.last or (messages[loop.index0 + 1].role != \"tool\") %}\n            {{- '<|im_end|>\\n' }}\n        {%- endif %}\n    {%- endif %}\n{%- endfor %}\n{%- if add_generation_prompt %}\n    {{- '<|im_start|>assistant\\n' }}\n    {%- if open_thinking is defined and open_thinking is true %}\n        {{- '<think>\\n' }}\n    {%- else %}\n        {{- '<think>\\n\\n</think>\\n\\n' }}\n    {%- endif %}\n{%- endif %}",
        "tokenizer_class": "PreTrainedTokenizerFast"
    }

    with open(os.path.join(tokenizer_dir, "tokenizer_config.json"), "w", encoding="utf-8") as f:
        json.dump(config, f, ensure_ascii=False, indent=4)
    print("Tokenizer training completed.")

def eval_tokenizer(tokenizer_dir):
    from transformers import AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(tokenizer_dir)
    messages = [
        {"role": "system", "content": "You are Sapling, a small and helpful assistant."},
        {"role": "user", "content": 'Where are you from?'},
        {"role": "assistant", "content": 'I am from the Moon.'},
        {"role": "user", "content": 'ඔබ ඇත්තටම කොහෙන්ද?'},
        {"role": "assistant", "content": 'මම ශ්‍රී ලංකාවෙන්.'}
    ]
    new_prompt = tokenizer.apply_chat_template(
        messages,
        tokenize=False
    )
    print('-'*100)
    print(new_prompt)
    print('-'*100)
    print('Vocab size:', len(tokenizer))
    model_inputs = tokenizer(new_prompt)
    print('Encoded length:', len(model_inputs['input_ids']))
    response = tokenizer.decode(model_inputs['input_ids'], skip_special_tokens=False)
    print('Decode round-trip OK:', response == new_prompt, "\n")
    print('-'*100)
    print('Compression test (chars/token):')
    test_texts = [
        # Sinhala samples
        "ශ්‍රී ලංකාව ඉන්දියන් සාගරයේ පිහිටි දූපතකි. එහි ඉතිහාසය වසර දෙදහස් පන්සියයකට වඩා පැරණි වන අතර, අනුරාධපුරය සහ පොළොන්නරුව වැනි පුරාණ නගර ලෝක උරුමයන් ලෙස නම් කර ඇත. තේ, කුරුඳු සහ මැණික් සඳහා ශ්‍රී ලංකාව ලොව පුරා ප්‍රසිද්ධය.",
        "පරිගණක ජාලයක් යනු දත්ත හුවමාරු කර ගැනීම සඳහා එකිනෙක සම්බන්ධ කර ඇති පරිගණක සමූහයකි. අන්තර්ජාලය ලොව විශාලතම පරිගණක ජාලයයි. සිසුන් තොරතුරු හා සන්නිවේදන තාක්ෂණය ඉගෙන ගැනීමේදී ජාල, දත්ත සමුදාය සහ ක්‍රමලේඛනය පිළිබඳ මූලික සංකල්ප අධ්‍යයනය කරයි.",
        # English samples
        "Large language models (LLMs) are a type of artificial intelligence (AI) trained on vast amounts of text data to understand and generate human-like language. These models use deep learning techniques, specifically transformers, to process and predict the next word in a sequence. LLMs like GPT-4, Llama, and Claude have demonstrated remarkable capabilities in coding, translation, and creative writing. However, they also face challenges such as hallucinations, where the model generates factually incorrect information, and the need for significant computational resources.",
        "The development of sustainable energy is crucial for the future of our planet. As climate change continues to impact global weather patterns, transitioning from fossil fuels to renewable sources like solar, wind, and hydroelectric power has become an urgent priority. Innovations in battery storage technology and smart grid management are essential to ensure a reliable energy supply. International cooperation and policy frameworks are also necessary to drive the global shift towards a greener economy and reduce carbon emissions.",
        # Mixed sample
        "Python යනු ඉහළ මට්ටමේ ක්‍රමලේඛන භාෂාවකි. It is widely used in data science, machine learning, and web development. සංවර්ධකයින්ට NumPy, Pandas, and PyTorch වැනි පුස්තකාල භාවිතයෙන් ඉක්මනින් යෙදුම් ගොඩනැගිය හැක. Whether you are a beginner or an expert, Python offers something for everyone.",
    ]
    
    total_compression = 0
    for i, text in enumerate(test_texts):
        encoded = tokenizer.encode(text)
        token_count = len(encoded)
        char_count = len(text)
        compression_ratio = char_count / token_count
        total_compression += compression_ratio
        print(f"Sample {i+1} | chars: {char_count:4} | tokens: {token_count:3} | chars/token: {compression_ratio:.2f}")
    
    print(f"Average chars/token: {total_compression / len(test_texts):.2f}")
    print('-'*100)
    print('Streaming decode (byte buffer) test:')
    input_ids = model_inputs['input_ids']
    token_cache = []
    for tid in input_ids:
        token_cache.append(tid)
        current_decode = tokenizer.decode(token_cache)
        if current_decode and '\ufffd' not in current_decode:
            display_ids = token_cache[0] if len(token_cache) == 1 else token_cache
            raw_tokens = [tokenizer.convert_ids_to_tokens(int(t)) for t in (token_cache if isinstance(token_cache, list) else [token_cache])]
            print(f'Token ID: {str(display_ids):15} -> Raw: {str(raw_tokens):20} -> Decode Str: {current_decode}')
            token_cache = []

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Train the Sapling English + Sinhala tokenizer")
    parser.add_argument('--data_paths', nargs='+', default=['../dataset/tokenizer_en.jsonl', '../dataset/tokenizer_si.jsonl'],
                        help='jsonl files with {"text": ...} or {"conversations": [...]} lines; mix English and Sinhala here')
    parser.add_argument('--out_dir', default=TOKENIZER_DIR, help='where tokenizer.json and tokenizer_config.json are written')
    parser.add_argument('--vocab_size', type=int, default=VOCAB_SIZE)
    parser.add_argument('--max_lines', type=int, default=MAX_LINES, help='0 = all lines; N = first N lines of each file')
    args = parser.parse_args()
    train_tokenizer(args.data_paths, args.out_dir, args.vocab_size, max_lines=args.max_lines)
    eval_tokenizer(args.out_dir)
