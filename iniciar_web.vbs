Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = scriptDir

' Se usa python.exe (no pythonw) porque pythonw no se mantiene en segundo plano
' cuando se lanza desde WScript. La ventana se oculta con el segundo argumento 0.
cmd = chr(34) & ".venv\Scripts\python.exe" & chr(34) & " " & chr(34) & "main.py" & chr(34) & " web"
WshShell.Run cmd, 0, False

Set fso = Nothing
Set WshShell = Nothing
