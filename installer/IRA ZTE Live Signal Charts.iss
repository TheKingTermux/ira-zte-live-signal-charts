#ifndef MyAppVersion
  #define MyAppVersion "dev"
#endif

#define MyAppName "IRA ZTE Live Signal Charts"
#define MyAppExeName "IRA ZTE Live Signal Charts.exe"

[Setup]
AppId={{7F3E5E91-8D15-4B7C-AE61-1A2B3C4D5E6F}}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
; Judul tanpa nomor versi: tanpa AppVerName, Inno Setup memakai "{AppName} version {AppVersion}"
; sebagai nama di Aplikasi Terpasang/Uninstall. Nomor versi tetap tampil di kolom Versi (AppVersion).
AppVerName={#MyAppName}
UninstallDisplayName={#MyAppName}
AppPublisher=TheKingTermux\nAppCopyright=Copyright (c) TheKingTermux\nAppPublisherURL=https://github.com/TheKingTermux/ira-zte-live-signal-charts\nAppSupportURL=https://github.com/TheKingTermux/ira-zte-live-signal-charts/issues\nAppUpdatesURL=https://github.com/TheKingTermux/ira-zte-live-signal-charts/releases\nVersionInfoCompany=TheKingTermux\nVersionInfoDescription=IRA ZTE Live Signal Charts Setup Installer\nVersionInfoProductName=IRA ZTE Live Signal Charts\nVersionInfoCopyright=Copyright (c) TheKingTermux\nVersionInfoTextVersion={#MyAppVersion}
; Windows Property System only loads file property handlers registered per-computer in HKLM.
; Elevation is required so Explorer can read .tkt metadata without first launching the app.
PrivilegesRequired=admin
DefaultDirName={autopf}\IRA ZTE Live Signal Charts
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=IRA ZTE Live Signal Charts Setup {#MyAppVersion}
SetupIconFile=..\build-assets\icons\IRA ZTE Live Signal Charts.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
ArchitecturesInstallIn64BitMode=x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked
; dontinheritcheck: pilihan instalasi sebelumnya TIDAK dipulihkan, karena status sebenarnya bisa sudah diubah pengguna
; dari Pengaturan aplikasi atau Task Manager; hanya mencentang di sini yang mengaktifkannya.
Name: "startup"; Description: "Jalankan {#MyAppName} saat &Windows dimulai"; GroupDescription: "Opsi tambahan:"; Flags: unchecked dontinheritcheck

[Files]
Source: "..\dist\IRA ZTE Live Signal Charts Portable {#MyAppVersion}.exe"; DestDir: "{app}"; DestName: "{#MyAppExeName}"; Flags: ignoreversion
Source: "..\dist\IRA ZTE Live Signal Charts Portable {#MyAppVersion}.exe.metadata.json"; DestDir: "{app}"; DestName: "{#MyAppExeName}.metadata.json"; Flags: ignoreversion
Source: "..\\dist\\IRA ZTE TKT Property Handler {#MyAppVersion}.dll"; DestDir: "{app}"; DestName: "tkt_property_handler.dll"; Flags: ignoreversion
Source: "..\\windows\\tkt_property_schema.xml"; DestDir: "{app}"; DestName: "tkt_property_schema.xml"; Flags: ignoreversion

; Entri startup (Task Manager > Aplikasi startup) ditulis lewat [Code] di bawah (RegisterStartupEntry), bukan [Registry],
; agar status Aktif/Nonaktif yang sudah dipilih pengguna tidak tertimpa saat upgrade.

[Registry]
; Machine-wide COM/property-handler registration is required by Windows Property System.
Root: HKLM; Subkey: "SOFTWARE\\Classes\\CLSID\\{{8D56B2A1-74F3-4C1A-9B81-5D42910A7731}}"; ValueType: string; ValueName: ""; ValueData: "TKT Backup Property Handler"; Flags: uninsdeletekey
Root: HKLM; Subkey: "SOFTWARE\\Classes\\CLSID\\{{8D56B2A1-74F3-4C1A-9B81-5D42910A7731}}\\InprocServer32"; ValueType: string; ValueName: ""; ValueData: "{app}\\tkt_property_handler.dll"; Flags: uninsdeletekey
Root: HKLM; Subkey: "SOFTWARE\\Classes\\CLSID\\{{8D56B2A1-74F3-4C1A-9B81-5D42910A7731}}\\InprocServer32"; ValueType: string; ValueName: "ThreadingModel"; ValueData: "Apartment"
Root: HKLM; Subkey: "SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\PropertySystem\\PropertyHandlers\\.tkt"; ValueType: string; ValueName: ""; ValueData: "{{8D56B2A1-74F3-4C1A-9B81-5D42910A7731}}"; Flags: uninsdeletekey

[UninstallRun]
; Remove per-user COM/ShellEx registration created when the application was launched.
Filename: "{sys}\\regsvr32.exe"; Parameters: "/u /s ""{app}\\tkt_property_handler.dll"""; Flags: runhidden waituntilterminated; StatusMsg: "Removing TKT Explorer metadata handler..."

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: postinstall nowait skipifsilent

[Code]
// Cek apakah folder tujuan bisa dipakai TANPA error "Access is denied" di tengah instalasi.
function IsDirectoryWritable(const Dir: String): Boolean;
var
  Probe: String;
begin
  Probe := AddBackslash(Dir) + 'ira_write_test.tmp';
  Result := SaveStringToFile(Probe, 'ok', False);
  if Result then
    DeleteFile(Probe);
end;

// Folder induk terdekat yang sudah ada (mis. D:\ untuk D:\IRA ZTE yang belum dibuat).
function NearestExistingDir(Dir: String): String;
var
  Parent: String;
  I: Integer;
begin
  Result := RemoveBackslashUnlessRoot(Dir);
  for I := 1 to 32 do
  begin
    if DirExists(Result) then
      Exit;
    Parent := ExtractFileDir(Result);
    if (Parent = '') or (Parent = Result) then
      Break;
    Result := Parent;
  end;
  Result := '';
end;

// Folder yang sudah ada diuji dengan membuat berkas; folder yang belum ada diuji dengan membuat
// sub-folder di induk terdekat (di akar drive biasanya pengguna boleh membuat folder, bukan berkas).
function CanInstallToDir(const Dir: String): Boolean;
var
  Parent, Probe: String;
begin
  if DirExists(Dir) then
  begin
    Result := IsDirectoryWritable(Dir);
    Exit;
  end;
  Parent := NearestExistingDir(Dir);
  if Parent = '' then
  begin
    Result := False;
    Exit;
  end;
  Probe := AddBackslash(Parent) + 'ira_write_test_dir';
  Result := CreateDir(Probe);
  if Result then
    RemoveDir(Probe);
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if CurPageID = wpSelectDir then
  begin
    if not CanInstallToDir(WizardDirValue) then
    begin
      if IsAdminInstallMode then
        MsgBox('Folder tujuan tidak bisa ditulis, bahkan dengan hak administrator.' + #13#10 + #13#10 +
               'Pilih folder lain.', mbError, MB_OK)
      else
        MsgBox('Akses ditolak: folder tujuan memerlukan hak administrator.' + #13#10 + #13#10 +
               'Pilih folder yang bisa Anda tulis (contoh: D:\IRA ZTE), atau jalankan ulang installer ' +
               'dan pilih "Install for all users" agar bisa memasang ke folder tersebut.', mbError, MB_OK);
      Result := False;
    end;
  end;
end;

const
  StartupRunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';
  StartupApprovedKey = 'Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run';

// Daftarkan aplikasi di Task Manager > Aplikasi startup. Entri Run SELALU dibuat (agar tampil di daftar); yang menentukan
// Aktif/Nonaktif adalah nilai biner StartupApproved (02 00 00 00 ... = aktif, 03 00 00 00 ... = nonaktif).
//  - "Jalankan saat Windows dimulai" dicentang  -> Aktif.
//  - tidak dicentang, entri belum pernah ada     -> Nonaktif.
//  - tidak dicentang, entri sudah ada (upgrade)  -> status yang ada dipertahankan (mungkin diubah pengguna lewat
//    Task Manager atau Pengaturan aplikasi).
procedure RegisterStartupEntry;
var
  HadStatus: Boolean;
begin
  HadStatus := RegValueExists(HKCU, StartupApprovedKey, '{#MyAppName}');
  RegWriteStringValue(HKCU, StartupRunKey, '{#MyAppName}', '"' + ExpandConstant('{app}\{#MyAppExeName}') + '"');
  if WizardIsTaskSelected('startup') then
    RegWriteBinaryValue(HKCU, StartupApprovedKey, '{#MyAppName}', #2#0#0#0#0#0#0#0#0#0#0#0)
  else if not HadStatus then
    RegWriteBinaryValue(HKCU, StartupApprovedKey, '{#MyAppName}', #3#0#0#0#0#0#0#0#0#0#0#0);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    RegisterStartupEntry;
end;

// Hapus kedua nilai startup saat uninstall, termasuk jika diaktifkan belakangan dari Pengaturan aplikasi atau
// Task Manager, agar tidak tersisa entri yang menunjuk ke file yang sudah dihapus.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ResultCode: Integer;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    RegDeleteValue(HKCU, StartupRunKey, '{#MyAppName}');
    RegDeleteValue(HKCU, StartupApprovedKey, '{#MyAppName}');
    // Remove the unattended backup tasks so they cannot keep pointing at an uninstalled EXE.
    Exec(ExpandConstant('{sys}\schtasks.exe'),
      '/Delete /TN "IRA ZTE Live Signal Charts Automatic Backup" /F',
      '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    Exec(ExpandConstant('{sys}\schtasks.exe'),
      '/Delete /TN "IRA ZTE Live Signal Charts Backup Catch-up on Logon" /F',
      '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  end;
end;
