#define UNICODE
#define _UNICODE
#include <windows.h>
#include <shobjidl.h>
#include <shlwapi.h>
#include <propsys.h>
#include <propkey.h>
#include <propvarutil.h>
#include <string>
#include <iostream>

static const CLSID CLSID_TktPropertyHandler =
{0x8d56b2a1,0x74f3,0x4c1a,{0x9b,0x81,0x5d,0x42,0x91,0x0a,0x77,0x31}};
static const CLSID CLSID_TktScriptPropertyHandler =
{0x9f6a3d2e,0x41c7,0x4b55,{0x8e,0x32,0x73,0x2a,0x19,0x4f,0x60,0x11}};
static const PROPERTYKEY PKEY_TktOwner =
{ {0x6d8d55c2,0x28a7,0x4d89,{0x91,0x23,0x2a,0x70,0x6b,0x4f,0x18,0x02}}, 1 };
static const PROPERTYKEY PKEY_TktArchiveId =
{ {0x6d8d55c2,0x28a7,0x4d89,{0x91,0x23,0x2a,0x70,0x6b,0x4f,0x18,0x02}}, 2 };
static const PROPERTYKEY PKEY_TktSignatureStatus =
{ {0x6d8d55c2,0x28a7,0x4d89,{0x91,0x23,0x2a,0x70,0x6b,0x4f,0x18,0x02}}, 3 };
static const PROPERTYKEY PKEY_TktTrustStatus =
{ {0x6d8d55c2,0x28a7,0x4d89,{0x91,0x23,0x2a,0x70,0x6b,0x4f,0x18,0x02}}, 4 };

using RegisterFn = HRESULT (STDAPICALLTYPE*)();

static bool expect_string(IPropertyStore* store, REFPROPERTYKEY key, const wchar_t* expected) {
    PROPVARIANT value; PropVariantInit(&value);
    HRESULT hr = store->GetValue(key, &value);
    bool ok = SUCCEEDED(hr) && value.vt == VT_LPWSTR && value.pwszVal &&
              _wcsicmp(value.pwszVal, expected) == 0;
    PropVariantClear(&value);
    return ok;
}

static bool expect_author(IPropertyStore* store) {
    PROPVARIANT value; PropVariantInit(&value);
    HRESULT hr = store->GetValue(PKEY_Author, &value);
    bool ok = SUCCEEDED(hr) && value.vt == (VT_VECTOR | VT_LPWSTR) &&
              value.calpwstr.cElems == 1 &&
              _wcsicmp(value.calpwstr.pElems[0], L"CI Author") == 0;
    PropVariantClear(&value);
    return ok;
}

static bool expect_filetime(IPropertyStore* store, REFPROPERTYKEY key) {
    PROPVARIANT value; PropVariantInit(&value);
    HRESULT hr = store->GetValue(key, &value);
    bool ok = SUCCEEDED(hr) && value.vt == VT_FILETIME;
    PropVariantClear(&value);
    return ok;
}

static bool expect_keywords(IPropertyStore* store) {
    PROPVARIANT value; PropVariantInit(&value);
    HRESULT hr = store->GetValue(PKEY_Keywords, &value);
    bool ok = SUCCEEDED(hr) && value.vt == (VT_VECTOR | VT_LPWSTR) && value.calpwstr.cElems >= 2;
    bool hasCi = false;
    if (ok) for (ULONG i=0;i<value.calpwstr.cElems;i++) if (_wcsicmp(value.calpwstr.pElems[i],L"CI")==0) hasCi=true;
    PropVariantClear(&value);
    return ok && hasCi;
}

static bool check_store(IPropertyStore* store, const wchar_t* archiveId,
                        const wchar_t* signature, const wchar_t* trust) {
    const bool titleOk = expect_string(store, PKEY_Title, L"CI Metadata Fixture");
    const bool subjectOk = expect_string(store, PKEY_Subject, L"Native property-handler integration test");
    const bool ownerOk = expect_string(store, PKEY_TktOwner, L"CI Owner");
    const bool archiveOk = expect_string(store, PKEY_TktArchiveId, archiveId);
    const bool signatureOk = expect_string(store, PKEY_TktSignatureStatus, signature);
    const bool trustOk = expect_string(store, PKEY_TktTrustStatus, trust);
    const bool companyOk = expect_string(store, PKEY_Company, L"CI Owner");
    const bool copyrightOk = expect_string(store, PKEY_Copyright, L"Copyright (c) CI");
    const bool createdOk = expect_filetime(store, PKEY_DateCreated);
    const bool modifiedOk = expect_filetime(store, PKEY_DateModified);
    const bool keywordsOk = expect_keywords(store);
    const bool authorOk = expect_author(store);
    if (!(titleOk && subjectOk && ownerOk && archiveOk && signatureOk && trustOk &&
          companyOk && copyrightOk && createdOk && modifiedOk && keywordsOk && authorOk)) {
        std::wcerr << L"Property checks: title=" << titleOk << L", subject=" << subjectOk
                   << L", owner=" << ownerOk << L", archive=" << archiveOk
                   << L", signature=" << signatureOk << L", trust=" << trustOk
                   << L", company=" << companyOk << L", copyright=" << copyrightOk
                   << L", created=" << createdOk << L", modified=" << modifiedOk
                   << L", keywords=" << keywordsOk << L", author=" << authorOk << L"\\n";
    }
    return titleOk && subjectOk && ownerOk && archiveOk && signatureOk && trustOk &&
           companyOk && copyrightOk && createdOk && modifiedOk && keywordsOk && authorOk;
}

// Exercise the exact Windows Property System entry point used by Explorer.
// Direct CoCreateInstance tests alone do not prove the .tkt extension is wired to
// this handler or that Explorer can obtain the property store for a real path.
static bool check_via_property_system(const std::wstring& path, const wchar_t* archiveId,
                                      const wchar_t* signature, const wchar_t* trust) {
    IPropertyStore* store = nullptr;
    HRESULT hr = PSGetPropertyStoreFromParsingName(
        path.c_str(), nullptr, GPS_DEFAULT, IID_PPV_ARGS(&store));
    if (FAILED(hr) || !store) {
        std::wcerr << L"PSGetPropertyStoreFromParsingName failed: 0x"
                   << std::hex << static_cast<unsigned long>(hr) << L" for " << path << L"\\n";
        return false;
    }
    bool ok = check_store(store, archiveId, signature, trust);
    store->Release();
    return ok;
}

static bool set_registry_default(HKEY root, const std::wstring& keyPath, const std::wstring& value) {
    HKEY key = nullptr;
    LONG rc = RegCreateKeyExW(root, keyPath.c_str(), 0, nullptr, 0, KEY_SET_VALUE, nullptr, &key, nullptr);
    if (rc != ERROR_SUCCESS) return false;
    rc = RegSetValueExW(key, nullptr, 0, REG_SZ,
                        reinterpret_cast<const BYTE*>(value.c_str()),
                        static_cast<DWORD>((value.size() + 1) * sizeof(wchar_t)));
    RegCloseKey(key);
    return rc == ERROR_SUCCESS;
}

static bool set_registry_named_value(HKEY root, const std::wstring& keyPath,
                                      const std::wstring& name, const std::wstring& value) {
    HKEY key = nullptr;
    LONG rc = RegCreateKeyExW(root, keyPath.c_str(), 0, nullptr, 0, KEY_SET_VALUE, nullptr, &key, nullptr);
    if (rc != ERROR_SUCCESS) return false;
    rc = RegSetValueExW(key, name.c_str(), 0, REG_SZ,
                        reinterpret_cast<const BYTE*>(value.c_str()),
                        static_cast<DWORD>((value.size() + 1) * sizeof(wchar_t)));
    RegCloseKey(key);
    return rc == ERROR_SUCCESS;
}

static bool register_machine_handler(const std::wstring& dllPath) {
    const std::wstring clsid = L"{8D56B2A1-74F3-4C1A-9B81-5D42910A7731}";
    const std::wstring clsidKey = L"SOFTWARE\\Classes\\CLSID\\" + clsid;
    const std::wstring serverKey = clsidKey + L"\\InprocServer32";
    const std::wstring handlerKey = L"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\PropertySystem\\PropertyHandlers\\.tkt";
    return set_registry_default(HKEY_LOCAL_MACHINE, clsidKey, L"TKT Backup Property Handler") &&
           set_registry_default(HKEY_LOCAL_MACHINE, serverKey, dllPath) &&
           set_registry_named_value(HKEY_LOCAL_MACHINE, serverKey, L"ThreadingModel", L"Apartment") &&
           set_registry_default(HKEY_LOCAL_MACHINE, handlerKey, clsid);
}

static bool check_script(const std::wstring& path, const wchar_t* signature = L"unsigned", const wchar_t* trust = L"not_applicable") {
    IInitializeWithFile* init = nullptr;
    HRESULT hr = CoCreateInstance(CLSID_TktScriptPropertyHandler, nullptr, CLSCTX_INPROC_SERVER,
                                  IID_IInitializeWithFile, (void**)&init);
    if (FAILED(hr) || !init) return false;
    hr = init->Initialize(path.c_str(), STGM_READ);
    IPropertyStore* store = nullptr;
    if (SUCCEEDED(hr)) hr = init->QueryInterface(IID_IPropertyStore, (void**)&store);
    bool ok = SUCCEEDED(hr) && store &&
              check_store(store, L"CI-SCRIPT-ARCHIVE", signature, trust);
    if (store) store->Release();
    init->Release();
    return ok;
}

static bool check_tkt(const std::wstring& path, bool encrypted) {
    IStream* stream = nullptr;
    HRESULT hr = SHCreateStreamOnFileEx(path.c_str(), STGM_READ | STGM_SHARE_DENY_NONE,
                                         FILE_ATTRIBUTE_NORMAL, FALSE, nullptr, &stream);
    if (FAILED(hr) || !stream) return false;
    IInitializeWithStream* init = nullptr;
    hr = CoCreateInstance(CLSID_TktPropertyHandler, nullptr, CLSCTX_INPROC_SERVER,
                          IID_IInitializeWithStream, (void**)&init);
    if (SUCCEEDED(hr) && init) hr = init->Initialize(stream, STGM_READ);
    IPropertyStore* store = nullptr;
    if (SUCCEEDED(hr) && init) hr = init->QueryInterface(IID_IPropertyStore, (void**)&store);
    const wchar_t* archiveId = encrypted ? L"CI-ENCRYPTED-TKT-ARCHIVE" : L"CI-TKT-ARCHIVE";
    bool ok = SUCCEEDED(hr) && store &&
              check_store(store, archiveId, L"present-unverified", L"unknown");
    if (store) store->Release();
    if (init) init->Release();
    stream->Release();
    return ok;
}

int wmain(int argc, wchar_t** argv) {
    if (argc != 3) return 10;
    HRESULT initHr = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
    if (FAILED(initHr)) return 11;
    HMODULE dll = LoadLibraryW(argv[1]);
    if (!dll) { CoUninitialize(); return 12; }
    auto registerServer = (RegisterFn)GetProcAddress(dll, "DllRegisterServer");
    auto unregisterServer = (RegisterFn)GetProcAddress(dll, "DllUnregisterServer");
    if (!registerServer || !unregisterServer || FAILED(registerServer())) {
        FreeLibrary(dll); CoUninitialize(); return 13;
    }
    // Install the machine-wide registration that Windows Property System actually consults.
    // CI runs elevated; production installs this through the signed installer.
    const bool machineRegistrationOk = register_machine_handler(argv[1]);
    const wchar_t* associationPath = L"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\PropertySystem\\PropertyHandlers\\.tkt";
    HKEY associationKey = nullptr;
    LONG associationOpen = RegOpenKeyExW(HKEY_LOCAL_MACHINE, associationPath, 0, KEY_QUERY_VALUE, &associationKey);
    wchar_t associationClsid[128]{}; DWORD associationBytes = sizeof(associationClsid), associationType = 0;
    LONG associationRead = associationOpen == ERROR_SUCCESS
        ? RegQueryValueExW(associationKey, nullptr, nullptr, &associationType, (BYTE*)associationClsid, &associationBytes)
        : associationOpen;
    if (associationKey) RegCloseKey(associationKey);
    const bool associationOk = machineRegistrationOk && associationRead == ERROR_SUCCESS && associationType == REG_SZ &&
        _wcsicmp(associationClsid, L"{8D56B2A1-74F3-4C1A-9B81-5D42910A7731}") == 0;
    std::wstring root(argv[2]);
    bool scriptOk = check_script(root + L"\\sample.py");
    bool peOk = check_script(root + L"\\sample.exe", L"unsigned", L"not_applicable");
    const std::wstring plainTkt = root + L"\\sample.tkt";
    const std::wstring encryptedTkt = root + L"\\sample-encrypted.tkt";
    bool tktOk = check_tkt(plainTkt, false);
    bool encryptedOk = check_tkt(encryptedTkt, true);
    // These two checks are the acceptance gate: they use the Windows Property
    // System's extension lookup, not a direct COM activation of the CLSID.
    bool explorerTktOk = check_via_property_system(
        plainTkt, L"CI-TKT-ARCHIVE", L"present-unverified", L"unknown");
    bool explorerEncryptedOk = check_via_property_system(
        encryptedTkt, L"CI-ENCRYPTED-TKT-ARCHIVE", L"present-unverified", L"unknown");
    HRESULT unregisterHr = unregisterServer();
    RegDeleteTreeW(HKEY_LOCAL_MACHINE, L"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\PropertySystem\\PropertyHandlers\\.tkt");
    RegDeleteTreeW(HKEY_LOCAL_MACHINE, L"SOFTWARE\\Classes\\CLSID\\{8D56B2A1-74F3-4C1A-9B81-5D42910A7731}");
    FreeLibrary(dll);
    CoUninitialize();
    if (!associationOk || !scriptOk || !peOk || !tktOk || !encryptedOk ||
        !explorerTktOk || !explorerEncryptedOk || FAILED(unregisterHr)) {
        std::wcerr << L"Shell property handler COM smoke test failed: property-association=" << associationOk << L", script=" << scriptOk
                   << L", pe=" << peOk << L", tkt=" << tktOk << L", encrypted=" << encryptedOk << L"\n";
        return 1;
    }
    std::wcout << L"Shell property handler COM smoke test passed: source, PE, TKT, encrypted TKT.\n";
    return 0;
}
