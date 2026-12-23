# Offline test stimuli only. Windows PowerShell + local Mandarin voice, no microphone.
$ErrorActionPreference = "Stop"
$voice = New-Object -ComObject SAPI.SpVoice
$token = New-Object -ComObject SAPI.SpObjectToken
$token.SetId('HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens\MSTTS_V110_zhCN_HuihuiM')
$voice.Voice = $token
Write-Output $voice.Voice.GetDescription()
$qa = Join-Path $PSScriptRoot "..\work\qa"
New-Item -ItemType Directory -Path $qa -Force | Out-Null
$probes = @{
    "pineal" = "我想观察松果体"
    "third" = "我想看第三脑室"
    "fourth" = "我想看第四脑室"
    "hypothalamus" = "我想观察下丘脑"
    "pons" = "请帮我看脑桥"
    "pmj" = "我想看中脑脑桥交界"
    "melatonin" = "我想研究褪黑素"
}
foreach ($probe in $probes.GetEnumerator()) {
    $out = New-Object -ComObject SAPI.SpFileStream
    $out.Format.Type = 18
    $out.Open((Join-Path $qa ("test-indirect-" + $probe.Name + ".wav")), 3, $false)
    try {
        $voice.AudioOutputStream = $out
        $null = $voice.Speak($probe.Value)
    } finally { $out.Close() }
}
