Option Explicit

Dim fso, shell, scriptDir, scriptPath, command, exitCode
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
scriptPath = fso.BuildPath(scriptDir, "start-host-agent.ps1")
command = "powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass " & _
          "-WindowStyle Hidden -File """ & scriptPath & """"

' 0 = hidden window. The launcher waits so Task Scheduler records the real
' PowerShell exit code instead of reporting success immediately.
exitCode = shell.Run(command, 0, True)
WScript.Quit exitCode
