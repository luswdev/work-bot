$InstallPath = "$env:LOCALAPPDATA\work-bot"

if (Test-Path -Path $InstallPath) {
    Remove-Item -Path $InstallPath -Recurse -Force
    Write-Output "Clear old package: $InstallPath"
} 

Copy-Item -Path dist/work-bot -Destination "$env:LOCALAPPDATA" -Recurse

$StartMenuPath = "$env:APPDATA\Microsoft\Windows\Start Menu\Programs\Work Bot"

if (-not (Test-Path -Path $StartMenuPath)) {
    New-Item -ItemType Directory -Path $StartMenuPath
    Write-Output "Folder created at: $StartMenuPath"
} else {
    Write-Output "Folder already exists at: $StartMenuPath"
}

$TargetFilePath = "$InstallPath\work-bot.exe"
$ShortcutPath   = "$StartMenuPath\Work Bot.lnk"

$Shell    = New-Object -ComObject WScript.Shell
$Shortcut = $Shell.CreateShortcut($ShortcutPath)
$Shortcut.TargetPath       = $TargetFilePath
$Shortcut.WorkingDirectory = $InstallPath      # "Start in"
$Shortcut.IconLocation     = "$TargetFilePath,0"   # optional: use the exe's icon
$Shortcut.Description      = 'Work Bot'            # optional: hover text
$Shortcut.Save()

Write-Output "Shortcut created at: $ShortcutPath"
