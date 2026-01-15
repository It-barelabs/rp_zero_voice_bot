#!/usr/bin/env python3
"""
Raspberry Pi Voice Bot Test Suite

Runs a series of tests to verify the bot hardware and software are working correctly.

Usage:
    python test_bot.py [--server URL] [--full]

Options:
    --server URL    Server URL to test connection (default: http://192.168.1.213:7860)
    --full          Run full test including WebRTC connection test
"""

import sys
import os
import subprocess
import argparse
import time
import asyncio
from typing import Tuple, List

# Test results
PASS = "\033[92m[PASS]\033[0m"
FAIL = "\033[91m[FAIL]\033[0m"
WARN = "\033[93m[WARN]\033[0m"
INFO = "\033[94m[INFO]\033[0m"

results: List[Tuple[str, bool, str]] = []


def log_result(test_name: str, passed: bool, details: str = ""):
    """Log a test result."""
    results.append((test_name, passed, details))
    status = PASS if passed else FAIL
    print(f"{status} {test_name}")
    if details:
        print(f"       {details}")


def test_python_dependencies() -> bool:
    """Test that all required Python packages are installed."""
    print(f"\n{INFO} Testing Python dependencies...")

    required = [
        ("numpy", "numpy"),
        ("pyaudio", "pyaudio"),
        ("aiortc", "aiortc"),
        ("aiohttp", "aiohttp"),
        ("PIL", "pillow"),
    ]

    all_passed = True
    for module_name, package_name in required:
        try:
            __import__(module_name)
            log_result(f"Import {module_name}", True)
        except ImportError:
            log_result(f"Import {module_name}", False, f"Install with: pip install {package_name}")
            all_passed = False

    return all_passed


def test_alsa_available() -> bool:
    """Test that ALSA tools are available."""
    print(f"\n{INFO} Testing ALSA availability...")

    tools = ["arecord", "aplay", "amixer"]
    all_passed = True

    for tool in tools:
        try:
            result = subprocess.run([tool, "--version"], capture_output=True, timeout=5)
            log_result(f"ALSA tool: {tool}", result.returncode == 0)
            if result.returncode != 0:
                all_passed = False
        except FileNotFoundError:
            log_result(f"ALSA tool: {tool}", False, "Not found in PATH")
            all_passed = False
        except subprocess.TimeoutExpired:
            log_result(f"ALSA tool: {tool}", False, "Timeout")
            all_passed = False

    return all_passed


def test_audio_device() -> bool:
    """Test that the WM8960 audio device is available."""
    print(f"\n{INFO} Testing audio device...")

    CARD_NAME = "wm8960soundcard"

    # Check for sound card
    try:
        result = subprocess.run(["arecord", "-l"], capture_output=True, text=True, timeout=5)
        if CARD_NAME in result.stdout.lower():
            log_result(f"Audio card: {CARD_NAME}", True)
        else:
            log_result(f"Audio card: {CARD_NAME}", False, "Card not found in arecord -l output")
            print(f"       Available cards:\n{result.stdout}")
            return False
    except Exception as e:
        log_result(f"Audio card: {CARD_NAME}", False, str(e))
        return False

    # Check for playback device
    try:
        result = subprocess.run(["aplay", "-l"], capture_output=True, text=True, timeout=5)
        if CARD_NAME in result.stdout.lower():
            log_result(f"Playback device: {CARD_NAME}", True)
        else:
            log_result(f"Playback device: {CARD_NAME}", False, "Not found")
            return False
    except Exception as e:
        log_result(f"Playback device: {CARD_NAME}", False, str(e))
        return False

    return True


def test_mixer_settings() -> bool:
    """Test and display current mixer settings."""
    print(f"\n{INFO} Testing mixer settings...")

    CARD_NAME = "wm8960soundcard"

    critical_controls = [
        ("Capture", "cap", "Capture enabled"),
        ("ADC PCM", "255", "ADC volume at max (not muted)"),
    ]

    all_passed = True

    try:
        result = subprocess.run(
            ["amixer", "-D", f"hw:{CARD_NAME}", "contents"],
            capture_output=True, text=True, timeout=5
        )

        if result.returncode != 0:
            log_result("Mixer access", False, result.stderr)
            return False

        mixer_output = result.stdout

        # Check ADC PCM specifically (critical for mic)
        if "'ADC PCM'" in mixer_output:
            # Find ADC PCM value
            lines = mixer_output.split('\n')
            for i, line in enumerate(lines):
                if "'ADC PCM'" in line:
                    # Look for value in next few lines
                    for j in range(i, min(i+5, len(lines))):
                        if "values=" in lines[j]:
                            if "values=0" in lines[j]:
                                log_result("ADC PCM volume", False, "ADC PCM is 0 (MUTED!) - mic won't work")
                                all_passed = False
                            else:
                                log_result("ADC PCM volume", True, lines[j].strip())
                            break
                    break
        else:
            log_result("ADC PCM control", False, "Not found in mixer")
            all_passed = False

        # Check Capture
        if "'Capture'" in mixer_output:
            log_result("Capture control exists", True)
        else:
            log_result("Capture control exists", False)
            all_passed = False

    except Exception as e:
        log_result("Mixer settings", False, str(e))
        return False

    return all_passed


def test_mic_recording() -> bool:
    """Test microphone recording capability."""
    print(f"\n{INFO} Testing microphone recording...")

    CARD_NAME = "wm8960soundcard"
    test_file = "/tmp/test_recording.wav"

    # Record 1 second of audio
    try:
        print("       Recording 1 second of audio...")
        result = subprocess.run(
            ["arecord", "-D", f"hw:{CARD_NAME}", "-f", "S16_LE", "-r", "16000",
             "-c", "1", "-d", "1", test_file],
            capture_output=True, text=True, timeout=10
        )

        if result.returncode != 0:
            log_result("Mic recording", False, result.stderr)
            return False

        # Check file was created and has data
        if os.path.exists(test_file):
            size = os.path.getsize(test_file)
            if size > 1000:  # Should be ~32KB for 1 second
                log_result("Mic recording", True, f"Recorded {size} bytes")

                # Analyze audio level
                try:
                    import numpy as np
                    import wave
                    with wave.open(test_file, 'rb') as wf:
                        frames = wf.readframes(wf.getnframes())
                        audio = np.frombuffer(frames, dtype=np.int16)
                        peak = np.max(np.abs(audio))
                        rms = np.sqrt(np.mean(audio.astype(np.float32)**2))

                        if peak < 100:
                            log_result("Mic audio level", False,
                                      f"Peak={peak}, RMS={rms:.1f} - Mic may be muted or disconnected")
                            return False
                        else:
                            log_result("Mic audio level", True, f"Peak={peak}, RMS={rms:.1f}")
                except Exception as e:
                    print(f"       Could not analyze audio: {e}")

                return True
            else:
                log_result("Mic recording", False, f"File too small: {size} bytes")
                return False
        else:
            log_result("Mic recording", False, "Output file not created")
            return False

    except subprocess.TimeoutExpired:
        log_result("Mic recording", False, "Recording timed out")
        return False
    except Exception as e:
        log_result("Mic recording", False, str(e))
        return False
    finally:
        # Cleanup
        if os.path.exists(test_file):
            os.remove(test_file)


def test_speaker_playback() -> bool:
    """Test speaker playback capability."""
    print(f"\n{INFO} Testing speaker playback...")

    CARD_NAME = "wm8960soundcard"
    test_file = "/tmp/test_tone.wav"

    # Generate a test tone
    try:
        import numpy as np
        import wave

        # Generate 440Hz tone for 0.5 seconds
        sample_rate = 16000
        duration = 0.5
        frequency = 440

        t = np.linspace(0, duration, int(sample_rate * duration), False)
        tone = (np.sin(2 * np.pi * frequency * t) * 16000).astype(np.int16)

        # Make stereo
        stereo = np.column_stack((tone, tone)).flatten()

        # Write WAV file
        with wave.open(test_file, 'wb') as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(stereo.tobytes())

        log_result("Generate test tone", True, "440Hz sine wave")

    except Exception as e:
        log_result("Generate test tone", False, str(e))
        return False

    # Play the test tone
    try:
        print("       Playing test tone (you should hear a beep)...")
        result = subprocess.run(
            ["aplay", "-D", f"hw:{CARD_NAME}", test_file],
            capture_output=True, text=True, timeout=5
        )

        if result.returncode == 0:
            log_result("Speaker playback", True)
            return True
        else:
            log_result("Speaker playback", False, result.stderr)
            return False

    except subprocess.TimeoutExpired:
        log_result("Speaker playback", False, "Playback timed out")
        return False
    except Exception as e:
        log_result("Speaker playback", False, str(e))
        return False
    finally:
        if os.path.exists(test_file):
            os.remove(test_file)


def test_pyaudio_devices() -> bool:
    """Test PyAudio device enumeration."""
    print(f"\n{INFO} Testing PyAudio devices...")

    try:
        import pyaudio

        audio = pyaudio.PyAudio()
        device_count = audio.get_device_count()

        log_result("PyAudio initialization", True, f"{device_count} devices found")

        CARD_NAME = "wm8960soundcard"
        input_found = False
        output_found = False

        for i in range(device_count):
            try:
                info = audio.get_device_info_by_index(i)
                name = info['name']

                if CARD_NAME.lower() in name.lower():
                    if info['maxInputChannels'] > 0:
                        log_result(f"PyAudio input device", True, f"Index {i}: {name}")
                        input_found = True
                    if info['maxOutputChannels'] > 0:
                        log_result(f"PyAudio output device", True, f"Index {i}: {name}")
                        output_found = True
            except Exception:
                continue

        audio.terminate()

        if not input_found:
            log_result("PyAudio input device", False, f"{CARD_NAME} not found")
        if not output_found:
            log_result("PyAudio output device", False, f"{CARD_NAME} not found")

        return input_found and output_found

    except Exception as e:
        log_result("PyAudio initialization", False, str(e))
        return False


def test_network_connectivity(server_url: str) -> bool:
    """Test network connectivity to the server."""
    print(f"\n{INFO} Testing network connectivity...")

    import urllib.request
    import urllib.error

    # Test basic connectivity
    try:
        req = urllib.request.Request(server_url, method='GET')
        with urllib.request.urlopen(req, timeout=5) as response:
            log_result(f"Server reachable", True, f"{server_url} returned {response.status}")
            return True
    except urllib.error.URLError as e:
        log_result(f"Server reachable", False, f"{server_url} - {e.reason}")
        return False
    except Exception as e:
        log_result(f"Server reachable", False, str(e))
        return False


async def test_webrtc_connection(server_url: str) -> bool:
    """Test WebRTC connection to the server."""
    print(f"\n{INFO} Testing WebRTC connection...")

    try:
        from aiortc import RTCPeerConnection, RTCSessionDescription, RTCConfiguration, RTCIceServer
        import aiohttp

        config = RTCConfiguration(
            iceServers=[RTCIceServer(urls=["stun:stun.l.google.com:19302"])]
        )

        pc = RTCPeerConnection(configuration=config)

        # Add audio transceiver
        pc.addTransceiver("audio", direction="sendrecv")
        pc.addTransceiver("video", direction="sendrecv")

        # Create data channel
        dc = pc.createDataChannel("data", ordered=True)

        # Create offer
        await pc.setLocalDescription(await pc.createOffer())

        offer = {
            "sdp": pc.localDescription.sdp,
            "type": pc.localDescription.type
        }

        log_result("Create WebRTC offer", True)

        # Send offer to server
        async with aiohttp.ClientSession() as session:
            async with session.post(
                f"{server_url}/api/offer",
                json=offer,
                headers={"Content-Type": "application/json"},
                timeout=aiohttp.ClientTimeout(total=10)
            ) as response:
                if response.status == 200:
                    answer_data = await response.json()
                    log_result("Server accepted offer", True, f"pc_id: {answer_data.get('pc_id', 'N/A')}")

                    # Set remote description
                    answer = RTCSessionDescription(
                        sdp=answer_data["sdp"],
                        type=answer_data["type"]
                    )
                    await pc.setRemoteDescription(answer)
                    log_result("Set remote description", True)

                    # Wait briefly for connection
                    await asyncio.sleep(2)

                    state = pc.connectionState
                    if state in ["connected", "connecting"]:
                        log_result("WebRTC connection state", True, state)
                    else:
                        log_result("WebRTC connection state", False, state)

                    await pc.close()
                    return state in ["connected", "connecting"]
                else:
                    error = await response.text()
                    log_result("Server accepted offer", False, f"Status {response.status}: {error}")
                    await pc.close()
                    return False

    except Exception as e:
        log_result("WebRTC connection", False, str(e))
        return False


def print_summary():
    """Print test summary."""
    print("\n" + "=" * 60)
    print("TEST SUMMARY")
    print("=" * 60)

    passed = sum(1 for _, p, _ in results if p)
    failed = sum(1 for _, p, _ in results if not p)
    total = len(results)

    print(f"\nTotal: {total} tests")
    print(f"{PASS} Passed: {passed}")
    print(f"{FAIL} Failed: {failed}")

    if failed > 0:
        print(f"\n{FAIL} Failed tests:")
        for name, passed, details in results:
            if not passed:
                print(f"  - {name}")
                if details:
                    print(f"    {details}")

    print("\n" + "=" * 60)

    if failed == 0:
        print(f"{PASS} All tests passed! Bot should be working correctly.")
    else:
        print(f"{FAIL} Some tests failed. Please fix the issues above.")

    return failed == 0


def main():
    parser = argparse.ArgumentParser(description="Test Raspberry Pi Voice Bot")
    parser.add_argument(
        "--server",
        default="http://192.168.1.213:7860",
        help="Server URL to test"
    )
    parser.add_argument(
        "--full",
        action="store_true",
        help="Run full test including WebRTC connection"
    )
    args = parser.parse_args()

    print("=" * 60)
    print("RASPBERRY PI VOICE BOT TEST SUITE")
    print("=" * 60)
    print(f"Server: {args.server}")
    print(f"Full test: {args.full}")

    # Run tests
    test_python_dependencies()
    test_alsa_available()
    test_audio_device()
    test_mixer_settings()
    test_mic_recording()
    test_speaker_playback()
    test_pyaudio_devices()
    test_network_connectivity(args.server)

    if args.full:
        asyncio.run(test_webrtc_connection(args.server))

    # Print summary
    success = print_summary()
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
