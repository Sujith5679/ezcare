"""Optional playback through the installed Windows SAPI voices."""
import base64
import json
import os
import subprocess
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


def windows_voice(text, language, rate):
    if os.name != "nt":
        return None
    system = Path(os.environ.get("SystemRoot", r"C:\Windows"))
    powershell = system / "System32/WindowsPowerShell/v1.0/powershell.exe"
    if not powershell.is_file():
        return None
    command = base64.b64encode(SCRIPT.encode("utf-16-le")).decode("ascii")
    payload = json.dumps({"text": text, "language": language, "rate": rate}).encode("utf-8")
    environment = {name: value for name, value in os.environ.items()
                   if name.upper() in {"SYSTEMROOT", "WINDIR", "USERPROFILE", "TEMP", "TMP", "PATH"}}
    try:
        result = subprocess.run([str(powershell), "-NoLogo", "-NoProfile", "-NonInteractive", "-EncodedCommand", command],
                                input=payload, capture_output=True, env=environment, timeout=12,
                                creationflags=subprocess.CREATE_NO_WINDOW, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    audio = result.stdout
    if result.returncode == 0 and 44 <= len(audio) <= 12_000_000 and audio[:4] == b"RIFF" and audio[8:12] == b"WAVE":
        return audio
    return None
