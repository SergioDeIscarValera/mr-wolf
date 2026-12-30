# wolf-voice

Speech to text and text to speech on this machine: no service, no key, and no sound leaves it.

```python
voice = Transcriber()
dictation = Dictation(lambda sound: voice.hear(sound, ["worktree", "mr-wolf"]))
dictation.add(samples)  # 16-bit, one channel, 16 kHz, as it is spoken
await dictation.text()  # all that was said so far

await Speaker().say("Pasan los 297 tests.", "es")  # a WAV file
```

## How it works

| Module | Holds |
| --- | --- |
| `model` | The files of each model, pinned by their SHA-256. `python -m wolf_voice.model <name>` fetches one, once |
| `ability` | `Ability`: a `Transcriber` or a `Speaker` that is turned on and off as the deployment runs, and whose model is fetched when it is not on this machine |
| `worker` | The process that hears. It alone loads the model |
| `helper` | `Helper`: starts a process for the first thing asked of it and ends it a while after the last, so at rest it holds no memory |
| `transcriber` | `Transcriber`: asks that process for the text of a sound |
| `reader` | The process that speaks. It alone loads the model, and blends the voice |
| `speaker` | `Speaker`: asks that process for the sound of a text |
| `noticer` | The process that notices a voice, one for each conversation |
| `listener` | `Listener`: asks that process whether somebody speaks now |
| `turns` | Whose turn it is in a conversation, by the words: `breaks_in` tells "espera" from "vale", `patience` how long a silence lasts before it is the end |
| `phrases` | `Phrases`: what is still being written, in the pieces it can be said in |
| `dictation` | `Dictation`: the text of somebody who is still speaking. What was said is settled at each silence, or at the quietest moment before ten seconds, and not heard again |
| `spoken` | What is written as somebody would say it, in Spanish or English: figures, units, paths, initials |
| `numbers` | A number in words, agreeing with what it counts |
| `frames` | What goes between the two processes |
| `fake` | Processes that hear and speak with no model, for the tests of whatever holds a `Transcriber` or a `Speaker` |

The model that hears is [Parakeet Ultra](https://huggingface.co/moondream/parakeet-ultra),
of Moondream, from [Parakeet TDT 0.6B v3](https://huggingface.co/nvidia/parakeet-tdt-0.6b-v3)
of NVIDIA, both under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
It runs on [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx), whose wheel
brings all it needs. It tells by itself which of 25 European languages it
hears and writes the capitals and the marks. The words given to `hear` are
spelled as given when they are heard: names of projects, terms of the trade.

The model that notices is [Silero VAD](https://github.com/snakers4/silero-vad),
under the MIT licence: 2 MB on disk, 60 MB of memory for as long as a
conversation lasts, and less than a hundredth of a core. The rules of `turns`
are words and silences, not a model: no small one that runs here tells a remark
from an interruption in Spanish.

The model that speaks is [Supertonic 3](https://huggingface.co/Supertone/supertonic-3),
of Supertone, under [OpenRAIL-M](https://huggingface.co/Supertone/supertonic-3/blob/main/LICENSE),
which allows any use but the harmful ones it lists. The voice is nobody's: two
of its presets blended into a deeper, brisker one, in `BLEND`. It reads words
well and figures badly, so `spoken` writes every figure out first. Left alone
it says one Spanish z in five as an s; `castilian` spells them so that it says
one in twenty.

## What it takes

On a Ryzen of eight cores with no graphics card. To hear, with two threads:

| | |
| --- | --- |
| Disk | 640 MB, in `~/.cache/mr-wolf/voice` |
| Memory | 0.9 GB while somebody speaks, none a minute after |
| To load | 2 s, while the person starts to speak |
| To hear 5 s | 0.5 s |
| Words wrong, Spanish read aloud | 1.4 % |
| Words wrong, the same in a noisy room | 2 % |

Four threads hear in half the time and take twice the processor.

Of what else was measured there: Parakeet Redux had seven times the errors at
the same size, the 100 MB FastConformer ten times, and Whisper large-v3-turbo
took 3.4 s to hear 5 s.

To speak, with two threads:

| | |
| --- | --- |
| Disk | 140 MB, in the same place |
| Memory | 0.3 GB while it is heard, 0.5 GB at most, none a minute after |
| To load | 0.6 s |
| To say a sentence of 5 s | 1 s in Spanish |
| Processor | 0.5 s for each second heard |

One thread saves a quarter of the processor and leaves silences between the
pieces. Five steps instead of eight save another, and one Spanish z in four is
an s again. The weights unpacked save a twentieth and take 140 MB more.

## Where it breaks

- A language outside the 25 is written as if it were one of them.
- English terms with a strong accent are often misheard. The words given help
  and do not cure it.
- A word with a letter the model does not know, such as `C++`, is left out of
  the ones it expects.
- One dictation is heard at a time: two people at once wait for each other.
- A remark `turns` does not list, longer than two words, stops whoever speaks.
- Somebody who thinks for longer than `patience` allows is taken as done.

## Tests

```bash
uv run --frozen pytest services/wolf-voice/tests            # the gate, no model
uv run --frozen pytest services/wolf-voice/tests -m voice   # recorded speech, the real model
```
