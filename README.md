# Claude Opus 5.5 Pet

A desktop-style pet for exteraGram. It walks over the interface, falls with gravity, stands on message bubbles and the input field, talks, and reacts to Telegram activity.

**Current version:** `v0.1.0` (pre-release)

## Features

- Walking and idle animations
- Gravity and UI platform detection
- Drag and throw with velocity
- Accelerometer shake reaction
- Random phrases and Telegram event reactions
- Settings for size, gravity, wandering, phrases, reactions, and shake
- Optional GitHub release check, off by default; it only opens the release page and never installs updates
- No telemetry, message access, or automatic downloads

## Requirements

- exteraGram `12.10.6` or newer
- Tested on exteraGram `13.1.1`

## Installation

1. Download `opus55_pet.plugin`.
2. Open the file with exteraGram or copy it to the plugins directory.
3. Enable **Claude Opus 5.5 Pet** in the plugin list.
4. Configure it in the plugin settings.

## Usage

- Drag the pet to move it.
- Release or throw it; gravity takes over.
- Tap once or twice to make it jump.
- Shake the phone to toss it around.
- Open a chat, receive a message, or send one to trigger reactions.

## Updates

The plugin can check the latest published release in `VoltageMain/opus-5.5` once per day, including pre-releases. The check is disabled by default. When enabled or triggered manually, it only shows the release page. It does not download or install files.

## Repository

- `opus55_pet.plugin` — complete plugin with embedded sprites
- `src/opus55_pet.py` — plugin source with the sprite payload placeholder
- `tools/build_plugin.py` — builds the plugin from source and the local asset pack
- `requirements.txt` — build dependencies
- `CHANGELOG.md` — release history

## Development

The distributed plugin is `opus55_pet.plugin`. To rebuild it, place the Opus 5.5 asset pack at `opus55/assets/packs/opus55/poses/` and run:

```bash
pip install -r requirements.txt
python tools/build_plugin.py
```

The asset pack is not included in this repository.

## Privacy

The plugin runs locally. It does not collect analytics or send messages. The only network request is the optional GitHub release check, which is disabled by default and can be triggered manually from the settings.

## Credits

- Author: [@endware](https://t.me/endware)

## License

MIT. See [LICENSE](LICENSE).
