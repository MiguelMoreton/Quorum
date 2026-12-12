$ErrorActionPreference="Stop"
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$synth=[Windows.Media.SpeechSynthesis.SpeechSynthesizer,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
$stream=[Windows.Media.SpeechSynthesis.SpeechSynthesisStream,Windows.Media.SpeechSynthesis,ContentType=WindowsRuntime]
$voice=New-Object $synth.FullName
$spanish=$synth::AllVoices | Where-Object Language -Like "es-*" | Select-Object -First 1
if ($spanish) { $voice.Voice=$spanish }
$asTask=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -like 'IAsyncOperation*'
} | Select-Object -First 1
$task=$asTask.MakeGenericMethod($stream).Invoke($null,@($voice.SynthesizeTextToStreamAsync($env:LECTURA)))
$sound=$task.GetAwaiter().GetResult()
if ($env:WAV_PRUEBA) {
    $reader=[System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($sound)
    $writer=[IO.File]::Open($env:WAV_PRUEBA, [IO.FileMode]::CreateNew)
    try { $reader.CopyTo($writer) } finally { $writer.Dispose() }
} elseif ($env:ENSAYO_VOZ) { Write-Output $sound.Size }
else {
    $reader=[System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($sound)
    $player=New-Object System.Media.SoundPlayer
    $player.Stream=$reader
    $player.PlaySync()
}
