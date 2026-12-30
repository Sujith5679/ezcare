"""Local-only playback and dictation through installed Windows SAPI engines."""
import base64
import io
import json
import os
import subprocess
import wave
from pathlib import Path

SCRIPT = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$reader = New-Object System.IO.StreamReader([Console]::OpenStandardInput(), [Text.Encoding]::UTF8)
$params = ConvertFrom-Json ($reader.ReadToEnd())
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$output = New-Object System.IO.MemoryStream
try {
    $voice = $synth.GetInstalledVoices() | Where-Object {
        $_.Enabled -and $_.VoiceInfo.Culture.TwoLetterISOLanguageName -eq $params.language
    } | Select-Object -First 1
    if (-not $voice) { exit 3 }
    $synth.SelectVoice($voice.VoiceInfo.Name)
    $synth.Rate = $params.rate
    $synth.SetOutputToWaveStream($output)
    $synth.Speak([string]$params.text)
    $synth.SetOutputToNull()
    $bytes = $output.ToArray()
    [Console]::OpenStandardOutput().Write($bytes, 0, $bytes.Length)
} finally {
    $synth.Dispose()
    $output.Dispose()
}
"""

SPEECH_ASSEMBLY = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
"""

RECOGNIZERS = """
[System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() |
    ForEach-Object { $_.Culture.TwoLetterISOLanguageName }
"""

DICTATION = """
$recognizers = [System.Speech.Recognition.SpeechRecognitionEngine]::InstalledRecognizers() |
    Where-Object { $_.Culture.TwoLetterISOLanguageName -eq $language }
$engineInfo = $recognizers | Sort-Object -Property @{
    Expression = { $_.Culture.Name -ne "$language-IN" }
} | Select-Object -First 1
if (-not $engineInfo) { exit 3 }
$engine = New-Object System.Speech.Recognition.SpeechRecognitionEngine($engineInfo.Id)
$inputWave = New-Object System.IO.MemoryStream
try {
    [Console]::OpenStandardInput().CopyTo($inputWave)
    $inputWave.Position = 0
    $engine.SetInputToWaveStream($inputWave)
    $engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
    $engine.InitialSilenceTimeout = [TimeSpan]::FromSeconds(4)
    $engine.EndSilenceTimeout = [TimeSpan]::FromSeconds(1)
    $result = $engine.Recognize()
    if ($result -and $result.Confidence -ge 0.35) { $result.Text }
} finally {
    $engine.Dispose()
    $inputWave.Dispose()
}
"""

LANGUAGES = frozenset({"en", "hi", "ta"})
MAX_RECORD_SECONDS = 12
MAX_WAV = 16_000 * 2 * MAX_RECORD_SECONDS + 44


def powershell(script, payload=b"", timeout=12):
    if os.name != "nt":
        return None
    system = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    powershell = system / "System32/WindowsPowerShell/v1.0/powershell.exe"
    if not powershell.is_file():
        return None
    script = "[Console]::OutputEncoding = [Text.Encoding]::UTF8\n" + script
    command = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
    environment = {name: value for name, value in os.environ.items()
                   if name.upper() in {"SYSTEMROOT", "WINDIR", "USERPROFILE", "TEMP", "TMP", "PATH"}}
    try:
        return subprocess.run([str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", command],
                              input=payload, capture_output=True, env=environment, timeout=timeout,
                              creationflags=subprocess.CREATE_NO_WINDOW, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None


def windows_voice(text, language, rate):
    payload = json.dumps({"text": text, "language": language, "rate": rate}).encode("utf-8")
    result = powershell(SCRIPT, payload)
    if result is None or result.returncode:
        return None
    audio = result.stdout
    if 44 <= len(audio) <= 12_000_000 and audio[:4] == b"RIFF" and audio[8:12] == b"WAVE":
        return audio
    return None


def available_dictation():
    result = powershell(SPEECH_ASSEMBLY + RECOGNIZERS, timeout=4)
    if result is None or result.returncode:
        return []
    return sorted(LANGUAGES.intersection(result.stdout.decode("utf-8-sig", errors="replace").split()))


def valid_recording(payload):
    if not 44 < len(payload) <= MAX_WAV:
        return False
    try:
        with wave.open(io.BytesIO(payload), "rb") as audio:
            if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, 16_000):
                return False
            frames = audio.getnframes()
            return (0 < frames <= MAX_RECORD_SECONDS * 16_000
                    and len(audio.readframes(frames)) == 2 * frames)
    except (wave.Error, EOFError):
        return False


def windows_dictation(payload, language):
    if language not in LANGUAGES:
        return None
    result = powershell(SPEECH_ASSEMBLY + f"$language = '{language}'\n" + DICTATION, payload, timeout=16)
    if result is None or result.returncode:
        return None
    return result.stdout.decode("utf-8-sig", errors="replace").strip()[:1800]
