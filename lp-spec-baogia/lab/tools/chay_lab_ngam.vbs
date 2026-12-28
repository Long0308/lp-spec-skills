' Goi chay_lab.ps1 khong hien cua so (dung cho loi tat Startup).
Set fso = CreateObject("Scripting.FileSystemObject")
here = fso.GetParentFolderName(WScript.ScriptFullName)
CreateObject("WScript.Shell").Run "powershell.exe -NoProfile -ExecutionPolicy Bypass -File """ & here & "\chay_lab.ps1""", 0, False
