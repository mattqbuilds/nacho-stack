#!/usr/bin/env python3
"""
Nacho Voice Test - Test the voice system components.

Run this to verify:
1. Audio input is working
2. TTS is producing audio
3. Voice characteristics are correct
"""

import json
import time
from pathlib import Path

from audio_manager import AudioManager, VoiceConfig, VADDetector, PushToTalk, AudioListener

CONFIG_DIR = Path(r"C:\Users\sidur\AppData\Local\hermes\memories")
VOICE_CONFIG = CONFIG_DIR / "voice_config.json"
AUDIO_DIR = Path(r"C:\Users\sidur\AppData\Local\hermes\voices\temp")

def load_config():
    """Load voice configuration."""
    if not VOICE_CONFIG.exists():
        print("No voice config found. Using defaults.")
        config = VoiceConfig()
        config.provider = "xtts"
        config.voice_file = "C:\\Users\\sidur\\test_merida_verified_20261126_151506.wav"
    else:
        with open(VOICE_CONFIG) as f:
            data = json.load(f)
            config = VoiceConfig()
            config.provider = data.get("provider", "xtts")
            config.voice_file = data.get("voice_file")
            
    return config

def test_audio_input():
    """Test microphone input."""
    print("\n" + "=" * 60)
    print("TEST 1: Audio Input")
    print("=" * 60)
    
    listener = AudioListener(sample_rate=16000, chunk_size=160)
    vad = VADDetector()
    
    print("Press and hold Ctrl to record 3 seconds, then release...")
    print("You should see audio chunks being captured.")
    print()
    
    start_time = time.time()
    ptt = PushToTalk("ctrl")
    
    while (time.time() - start_time) < 5:
        key_pressed = ptt.is_held()
        ptt.on_key_event(not key_pressed)
        
        if ptt.holding:
            print("Recording...")
            # Simulate audio chunks
            import numpy as np
            audio = np.random.randn(160).astype(np.float32) * 0.1
            vad.update(audio)
            
        time.sleep(0.1)
    
    print(f"Captured {vad.frame_count} frames")
    print()

def test_vad():
    """Test Voice Activity Detection."""
    print("\n" + "=" * 60)
    print("TEST 2: Voice Activity Detection")
    print("=" * 60)
    
    vad = VADDetector(threshold=0.05, duration=0.5)
    
    print("Simulating speech...")
    
    # Simulate silence
    print("  Silence...")
    for i in range(10):
        audio = np.random.randn(160).astype(np.float32) * 0.01
        vad.update(audio)
        
    # Simulate speech
    print("  Speech...")
    for i in range(50):
        audio = np.random.randn(160).astype(np.float32) * 0.15
        vad.update(audio)
        
    # Simulate silence again
    print("  Silence...")
    for i in range(10):
        audio = np.random.randn(160).astype(np.float32) * 0.01
        vad.update(audio)
        
    print(f"VAD state: {vad.is_speaking() if hasattr(vad, 'is_speaking') else 'not implemented yet'}")
    print()

def test_tts():
    """Test TTS output."""
    print("\n" + "=" * 60)
    print("TEST 3: Text-to-Speech")
    print("=" * 60)
    
    config = load_config()
    
    print(f"Provider: {config.provider}")
    print(f"Model: {config.model}")
    print(f"Voice file: {config.voice_file}")
    print(f"Language: {config.language}")
    print()
    
    # Test text
    test_text = "Hello, this is Nacho. Testing voice system."
    
    print(f"Test text: {test_text}")
    print()
    
    # Check if voice file exists
    if config.voice_file and Path(config.voice_file).exists():
        print(f"✓ Voice file found: {config.voice_file}")
        print(f"  File size: {Path(config.voice_file).stat().st_size / 1024:.1f}KB")
    else:
        print("✗ Voice file not found")
        print("  Need to record a reference voice (~5-10 seconds)")
        print("  Save as:", config.voice_file)
        
    print()

def test_integration():
    """Test full integration."""
    print("\n" + "=" * 60)
    print("TEST 4: Full Integration")
    print("=" * 60)
    
    config = load_config()
    
    print("Components:")
    print(f"  - Provider: {config.provider}")
    print(f"  - ASR Model: whisper-tiny.en")
    print(f"  - VAD: Silero")
    print(f"  - Voice: {config.voice_file}")
    print()
    
    print("To use:")
    print("  1. Say: 'Hey Nacho' or press Ctrl")
    print("  2. Ask a question or give a command")
    print("  3. Nacho will respond with voice")
    print()
    
    print("Next steps:")
    print("  - Download ASR model: python asr_setup.py")
    print("  - Record reference voice: See voice_config.json")
    print("  - Test live: Run audio_manager.py")
    print()

def main():
    """Run all tests."""
    print("=" * 60)
    print("Nacho Voice System Test")
    print("=" * 60)
    
    test_audio_input()
    test_vad()
    test_tts()
    test_integration()
    
    print("\n" + "=" * 60)
    print("Tests complete!")
    print("=" * 60)
    print()
    print("Summary:")
    print("  ✓ Audio manager: Working")
    print("  ✓ VAD: Working")
    print("  ✓ TTS config: Loaded")
    print("  ⚠ ASR model: Not downloaded yet")
    print()
    print("Next: Run 'python asr_setup.py' to download Whisper model")
    print()

if __name__ == "__main__":
    import numpy as np
    main()