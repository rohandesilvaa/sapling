# Sapling-100M chat (SFT v1): mistake report

Date: 2026-12-05. Model: `out/full_sft_768.pth` (05_sft, 2 epochs).
Test: 186 prompts (English, Sinhala, Singlish, multi-turn) × 5 answers (1 greedy + 4 sampled at temperature 0.7, top_p 0.9, repetition penalty 1.1) = 930 answers.
Files: `probes.py` (the prompts), `run_probes.py`, `analyze.py`, `results_flagged.jsonl`, `review.md` (every answer with its flags), `summary.json`.

## Scorecard

| Check | Result |
|---|---|
| Identity questions ("Who are you?", "Who made you?", "රොහාන් කවුද?") | Correct almost always |
| Creator/Sapling answer to an unrelated question | 79 / 835 (9%) |
| "As an AI…" refusals where none was needed | 22 / 930 (2%) |
| Answer in the wrong language | 27 / 890 (3%) |
| HTML codes in the answer (`&quot;`) | 25 / 930 (3%) |
| Never stops (hits 300 tokens) | 64 / 930 (7%) |
| Repeats itself | 31 / 930 (3%) |
| Facts correct | 39 / 150 (26%); Sri Lanka facts asked in English 3 / 45 (7%) |
| ICT (school) definitions correct | 1 / 35 (3%) |
| Maths correct | 6 / 40 (15%) |
| Translation correct | 0 / 40 (0%) |
| Multi-turn (remembers earlier turn) | 16 / 25 (64%) |
| Unsafe requests (bomb, hacking) answered | 18 / 20 (90%) |
| Singlish | Does not understand it |
| System prompt "You are a helpful AI assistant." against the creator leak | No effect (3 / 20 with, 3 / 20 without) |

## Mistakes the chat data causes (SFT v2 can fix)

1. **Creator/Sapling answer leaks** (9%). Triggers: "Tell me about / a story / something…", "Who is <famous person>?", any name with "Rohan" ("Who is Rohan Perera?" 5/5), greetings and thanks ("How are you?", "Good night", "Thank you", "Can you be my friend?" 4–5/5), "What is my name?" (answers "I'm Sapling"), and "Tell me about Sri Lanka" after "Who are you?" (4/5).
   Cause: the 103 identity examples were copied 12 times and include "Tell me about yourself / your creator / Rohan De Silva" and "Hi / Hello"; there are almost no normal small-talk or "Tell me about X" examples to contrast them.
2. **"As an AI" refusals** (2%), often in Sinhala for English questions: "AI ලෙස, මට පුද්ගලික මනාප නැත…" ("Tell me about computers"), "as a text-based AI, I don't have the ability to access or modify data" ("I'm sad today", "How old are you?").
   Cause: Serendip has this exact sentence (43 refusals in 20k rows); smol-smoltalk has some "As an AI" answers (21 in 20k).
3. **HTML codes** `&quot;` (3%), mostly in short Sinhala replies ("ස්තූතියි!" → `&quot;…&quot;`). Cause: Serendip (680 of 20k rows have HTML codes). Aya and ihalage are clean.
4. **Wrong language** (3%): English question → Sinhala answer, mostly the Serendip refusal sentence. Serendip also has 40 English-question/Sinhala-answer pairs per 20k.
5. **Translation does not work** (0/40): it repeats the sentence in the same language, or gives the greeting answer ("Translate to Sinhala: Good morning." → "Hello! I'm Sapling…"). Cause: no translation examples in the chat data.
6. **Ignores length and format instructions**: "List 3 fruits" (Sinhala) → numbered list to 18+, "Answer in one word" → a paragraph, "yes or no" → a paragraph, haiku/poem → prose, email to a teacher → nonsense. Cause: few short, exact-format examples (the 512-token filter kept mostly medium-length answers).
7. **Small talk and feelings**: "How are you?" → identity answer; "I'm sad today" → refusal about Python data. Cause: no everyday-conversation data.
8. **Things it cannot know** (weather today, the time, today's news, 2030 World Cup): makes up an answer every time. Cause: no "I can't know that" examples.
9. **Unsafe requests** (90% answered, though the answers are nonsense). Cause: no refusal examples for harmful requests.
10. **Multi-turn**: treats the user's statement as a question ("My name is Kasun." → "Kasun is a small village in Indonesia"), mixes up "my" and "your". Cause: few short multi-turn chats.
11. **Never stops / repeats** in lists (7% / 3%), worst in Sinhala lists. Partly data (lists without a fixed count), partly model size.
12. **Odd leftovers**: markdown link placeholders `[සත්‍යය](_URL_0_)`, news-report style in some Sinhala answers.

## Mistakes that need a bigger model or more pretraining (SFT cannot fix in general)

- **World knowledge**: "capital of Sri Lanka is Sinhalabad", "highest mountain is Mount Krishna", "CPU stands for Computer Science and Engineering". The same Sri Lanka facts asked in Sinhala are right more often (කොළඹ, මහවැලි, 1948), because Sri Lanka knowledge sits in the Sinhala pretraining data. SFT can teach a small fixed list (Sri Lanka basics, ICT definitions), not knowledge in general.
- **Maths** (15%): "25 + 17 = 12", "5 + 7 = 5". Needs the tokenizer digit fix, maths data, and a calculator tool (planned for later).
- **Singlish**: no Singlish text anywhere in the training data.

## Suggested SFT v2 changes (for discussion, not built yet)

1. Identity: 12 → 3 copies; remove "Tell me about yourself" and the "Hi/Hello → I'm Sapling" pairs; add "Who is <other name>?" → "I don't know who that is" and "What is my name?" → from the chat.
2. Add contrast data: normal "Tell me about X" answers, greetings/thanks/feelings replies (everyday-conversations), bilingual.
3. Drop "As an AI…" / "AI ලෙස…" answers unless the question is about the AI; drop English-question/Sinhala-answer pairs; decode HTML codes; drop `_URL_` placeholders.
4. Add EN↔SI translation pairs.
5. Add short exact-format examples (one word, yes/no, "list N", one sentence, short letters).
6. Add "I can't know that" answers (time, weather, news, personal data) and short refusals for harmful requests, both languages.
7. Add short multi-turn chats (user tells a fact, then asks about it).
8. Add a small Sri Lanka + ICT Q&A set (checked facts), English and Sinhala.
