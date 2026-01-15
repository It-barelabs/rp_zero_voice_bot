# Raspberry Pi Voice Bot

A hardware voice assistant interface for Pipecat WebRTC servers, designed for Raspberry Pi Zero 2 W with WM8960 audio HAT.

## Features

- Push-button to start/stop conversations
- Half-duplex audio (prevents bot from hearing itself)
- LCD debug display mode
- Systemd service for auto-start
- Low-latency WebRTC audio streaming

## Hardware Requirements

- Raspberry Pi Zero 2 W (or any Pi with WiFi)
- WM8960-based audio HAT (e.g., WhisPlay board)
- Speaker connected to audio HAT
- Button for triggering connections

## Software Requirements

- Raspberry Pi OS (Bookworm or later)
- Python 3.9+
- Pipecat server with SmallWebRTC transport

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/your-repo/rp_zero_voice_bot.git
cd rp_zero_voice_bot
```

### 2. Create virtual environment

```bash
python3 -m venv env
source env/bin/activate
```

### 3. Install dependencies

```bash
pip install numpy pyaudio aiortc aiohttp pillow
```

### 4. Install ALSA development libraries (if pyaudio fails)

```bash
sudo apt-get install portaudio19-dev python3-pyaudio
```

### 5. Configure environment

Create a `.env` file with your API keys:

```bash
cp .env.example .env
nano .env
```

## Usage

### Manual Run

```bash
# Basic usage
python bot_half_duplex.py --server http://YOUR_SERVER:7860

# With debug screen (shows logs on LCD)
python bot_half_duplex.py --server http://YOUR_SERVER:7860 --debug-screen

# List audio devices
python bot_half_duplex.py --list-devices
```

### Running Tests

Before running the bot, verify your setup:

```bash
# Basic hardware tests
python test_bot.py --server http://YOUR_SERVER:7860

# Full test including WebRTC connection
python test_bot.py --server http://YOUR_SERVER:7860 --full
```

### Running as a Service

1. Copy the service file:

```bash
sudo cp whisplay.service /etc/systemd/system/
```

2. Edit the service file to match your paths:

```bash
sudo nano /etc/systemd/system/whisplay.service
```

3. Enable and start the service:

```bash
sudo systemctl daemon-reload
sudo systemctl enable whisplay
sudo systemctl start whisplay
```

4. Check status:

```bash
sudo systemctl status whisplay
journalctl -u whisplay -f  # Follow logs
```

## Operation

1. **Start**: Press the button to connect to the Pipecat server
2. **Talk**: Speak after the LED turns green
3. **Listen**: Bot response plays through speaker (mic auto-mutes)
4. **End**: Press button again to disconnect

### LED Indicators

| Color | Status |
|-------|--------|
| Yellow | Connecting |
| Green | Connected |
| Blue | Data channel ready |
| Red | Error |
| Off | Disconnected |

## Troubleshooting

### Mic not recording

```bash
# Check ADC PCM is not muted
amixer -D hw:wm8960soundcard sget 'ADC PCM'

# Should show value like 255,255 (not 0,0)
# If muted, run:
amixer -D hw:wm8960soundcard sset 'ADC PCM' 255
```

### No audio output

```bash
# Test speaker
speaker-test -D hw:wm8960soundcard -c 2 -t sine

# Check speaker volume
amixer -D hw:wm8960soundcard sset 'Speaker' 120
```

### Bot hears itself

The bot uses half-duplex mode - if it's still hearing itself:
1. Increase `MUTE_DURATION` in the code (default 1.5s)
2. Increase `THRESHOLD` for voice detection (default 2500)

### Service not starting

```bash
# Check logs
journalctl -u whisplay -n 50

# Verify audio group membership
groups  # Should include 'audio'

# Test ALSA access
arecord -D hw:wm8960soundcard -d 1 /dev/null
```

## Project Structure

```
rp_zero_voice_bot/
├── bot_half_duplex.py      # Main bot script
├── bot.py                  # Simple bot (no echo prevention)
├── test_bot.py             # Hardware/software test suite
├── sync_to_rp.py           # Deploy script
├── whisplay.service        # Systemd service (system)
├── whisplay-user.service   # Systemd service (user)
├── PIPECAT_RP_GUIDE.md     # Detailed implementation guide
└── README.md               # This file
```

## Configuration

Key parameters in `bot_half_duplex.py`:

| Parameter | Default | Description |
|-----------|---------|-------------|
| `MUTE_DURATION` | 1.5s | How long to mute mic after bot speaks |
| `THRESHOLD` | 2500 | Audio level to detect bot speaking |
| `frames_per_buffer` | 1920 | Output buffer size (increase if crackling) |
| `SHOW_DEBUG_ON_SCREEN` | False | Show logs on LCD instead of logo |

## Deploying Updates

Use the sync script to deploy changes to your Pi:

```bash
# Edit sync_to_rp.py with your Pi's IP and paths
python sync_to_rp.py
```

## Documentation

See [PIPECAT_RP_GUIDE.md](PIPECAT_RP_GUIDE.md) for detailed technical documentation on:
- WebRTC implementation details
- Audio codec configuration
- Half-duplex echo prevention
- Performance optimization for Pi Zero

## License

MIT
