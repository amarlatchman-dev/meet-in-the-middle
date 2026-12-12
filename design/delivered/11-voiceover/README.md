# Halfwise reel hooks

Five lines; one Canadian and one Australian read of each. Brighter v2 direction: a smiling friend excited to get the group together, not a host reading a spot. Dry voice only. Files are edited for a tight start with no music, room tone or sound effects. 48 kHz, mono PCM WAV.

1. “Four friends. Four suburbs. Where's fair?”
2. “The friend who lives furthest always picks. Not today.”
3. “Where should we meet? Okay, sorted.”
4. “Guess where these friends should meet… now watch.”
5. “Plan your next hangout in thirty seconds.”

## Voice provenance

These are newly synthesized readings, not clips taken from existing recordings. No model weights or inference code are distributed here.

- **Canadian:** the [Piper Arctic model](https://huggingface.co/rhasspy/piper-voices/blob/main/en/en_US/arctic/medium/MODEL_CARD), speaker `jmk` only. [CMU ARCTIC](https://www.festvox.org/cmu_arctic/) identifies this as a Canadian English voice; its licence allows commercial use. Carnegie Mellon University, © 2004.
- **Australian:** `matilda` (`ophelia_darcy`), [DataCraftsmanAustralia's en_AU-librivox-medium](https://huggingface.co/DataCraftsmanAustralia/piper-en_AU-librivox-medium), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The model was fine-tuned from `en_GB-jenny_dioco-medium`, derived from the Jenny TTS dataset by **Jenny (Dioco)**. Training audio is public domain, recorded by LibriVox volunteers. See [upstream attribution](https://huggingface.co/DataCraftsmanAustralia/piper-en_AU-librivox-medium/blob/main/ATTRIBUTION.md).

The revised performances were synthesized and checked locally. New reads use [Resemble AI Chatterbox Turbo ONNX](https://huggingface.co/ResembleAI/chatterbox-turbo-ONNX) (MIT), conditioned only on the locally synthesized Piper voices listed above. The original scripts, regional pairings and delivery file names are unchanged. No music, effects, model weights or inference code are shipped. Please audition the energy and regional cadence on a phone before use.

