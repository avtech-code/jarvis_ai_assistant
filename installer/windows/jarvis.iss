; Windows installer stub for Jarvis (Inno Setup).
; Not implemented yet - Windows support comes later.

[Setup]
AppName=Jarvis
AppVersion=0.1.0
DefaultDirName={pf}\Jarvis

[Files]
Source: "body\target\release\jarvis-body.exe"; DestDir: "{app}"
