#include <cstring>
// Windows Explorer property handler for unencrypted .tkt ZIP archives.
// Reads metadata.json as the FIRST, ZIP_STORED member. Encrypted TKT envelopes
// intentionally expose no unauthenticated metadata to Explorer.
#define UNICODE
#define _UNICODE
#define _SILENCE_EXPERIMENTAL_COROUTINE_DEPRECATION_WARNINGS
#include <windows.h>
#include <shobjidl.h>
#include <shlobj.h>
#include <propsys.h>
#include <shellapi.h>
#include <new>
#include <propkey.h>
#include <propvarutil.h>
#include <winrt/base.h>
#include <wintrust.h>
#include <softpub.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Data.Json.h>
#include <string>
#include <vector>
#include <algorithm>
#include <cstdint>

#pragma comment(lib, "propsys.lib")
#pragma comment(lib, "windowsapp.lib")

static const CLSID CLSID_TktPropertyHandler =
{0x8d56b2a1,0x74f3,0x4c1a,{0x9b,0x81,0x5d,0x42,0x91,0x0a,0x77,0x31}};
static const CLSID CLSID_TktScriptPropertyHandler =
{0x9f6a3d2e,0x41c7,0x4b55,{0x8e,0x32,0x73,0x2a,0x19,0x4f,0x60,0x11}};
static HMODULE g_module = nullptr;
static long g_objects = 0;
static long g_locks = 0;

static const PROPERTYKEY PKEY_TktOwner =
{ {0x6d8d55c2,0x28a7,0x4d89,{0x91,0x23,0x2a,0x70,0x6b,0x4f,0x18,0x02}}, 1 };
static const PROPERTYKEY PKEY_TktArchiveId =
{ {0x6d8d55c2,0x28a7,0x4d89,{0x91,0x23,0x2a,0x70,0x6b,0x4f,0x18,0x02}}, 2 };
static const PROPERTYKEY PKEY_TktSignatureStatus =
{ {0x6d8d55c2,0x28a7,0x4d89,{0x91,0x23,0x2a,0x70,0x6b,0x4f,0x18,0x02}}, 3 };
static const PROPERTYKEY PKEY_TktTrustStatus =
{ {0x6d8d55c2,0x28a7,0x4d89,{0x91,0x23,0x2a,0x70,0x6b,0x4f,0x18,0x02}}, 4 };

static std::wstring widen(const std::string& s) {
    if (s.empty()) return L"";
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), nullptr, 0);
    if (!n) return L"";
    std::wstring out(n, L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), (int)s.size(), out.data(), n);
    return out;
}
static std::wstring json_string(const winrt::Windows::Data::Json::JsonObject& o, const wchar_t* key) {
    auto k = winrt::hstring(key);
    if (!o.HasKey(k)) return L"";
    auto v = o.GetNamedValue(k);
    if (v.ValueType() != winrt::Windows::Data::Json::JsonValueType::String) return L"";
    return v.GetString().c_str();
}
static bool read_exact(IStream* s, void* p, ULONG n) {
    ULONG got = 0;
    return SUCCEEDED(s->Read(p, n, &got)) && got == n;
}
static uint16_t u16(const BYTE* p) { return (uint16_t)(p[0] | (p[1] << 8)); }
static uint32_t u32(const BYTE* p) { return (uint32_t)p[0] | ((uint32_t)p[1]<<8) | ((uint32_t)p[2]<<16) | ((uint32_t)p[3]<<24); }

class TktHandler : public IInitializeWithStream, public IInitializeWithFile, public IPropertyStore {
    ULONG refs = 1;
    std::vector<std::pair<PROPERTYKEY, PROPVARIANT>> values;
    bool initialized = false;
    void store_value(REFPROPERTYKEY key, PROPVARIANT& pv) {
        for (auto& item : values) {
            if (IsEqualPropertyKey(item.first, key)) {
                PropVariantClear(&item.second);
                item.second = pv;
                PropVariantInit(&pv);
                return;
            }
        }
        values.emplace_back(key, pv);
        PropVariantInit(&pv);
    }
    void add_string(REFPROPERTYKEY key, const std::wstring& value) {
        if (value.empty()) return;
        PROPVARIANT pv; PropVariantInit(&pv);
        if (SUCCEEDED(InitPropVariantFromString(value.c_str(), &pv))) store_value(key, pv);
    }
    void add_string_vector(REFPROPERTYKEY key, const std::wstring& value) {
        if (value.empty()) return;
        PCWSTR items[] = { value.c_str() };
        PROPVARIANT pv; PropVariantInit(&pv);
        if (SUCCEEDED(InitPropVariantFromStringVector(items, 1, &pv))) store_value(key, pv);
    }
    void add_date(REFPROPERTYKEY key, const std::wstring& iso) {
        // Convert canonical UTC RFC3339 timestamps to FILETIME.
        if (iso.size() < 19) return;
        SYSTEMTIME st{};
        try {
            st.wYear=(WORD)std::stoi(iso.substr(0,4)); st.wMonth=(WORD)std::stoi(iso.substr(5,2));
            st.wDay=(WORD)std::stoi(iso.substr(8,2)); st.wHour=(WORD)std::stoi(iso.substr(11,2));
            st.wMinute=(WORD)std::stoi(iso.substr(14,2)); st.wSecond=(WORD)std::stoi(iso.substr(17,2));
        } catch (...) { return; }
        FILETIME ft{};
        if (!SystemTimeToFileTime(&st, &ft)) return;
        PROPVARIANT pv; PropVariantInit(&pv);
        if (SUCCEEDED(InitPropVariantFromFileTime(&ft, &pv))) store_value(key, pv);
    }
    std::wstring version_string(const BYTE* data, const wchar_t* name) {
        struct LANGANDCODEPAGE { WORD language; WORD codepage; };
        LANGANDCODEPAGE* translation=nullptr; UINT count=0;
        if (!VerQueryValueW((void*)data,L"\\VarFileInfo\\Translation",(LPVOID*)&translation,&count) || !count) return L"";
        wchar_t query[256]{};
        swprintf_s(query,_countof(query),L"\\StringFileInfo\\%04x%04x\\%s",translation[0].language,translation[0].codepage,name);
        wchar_t* value=nullptr; UINT length=0;
        if (!VerQueryValueW((void*)data,query,(LPVOID*)&value,&length) || !value || !length) return L"";
        return std::wstring(value);
    }
    LONG verify_authenticode(LPCWSTR path) {
        WINTRUST_FILE_INFO fileInfo{};
        fileInfo.cbStruct = sizeof(fileInfo);
        fileInfo.pcwszFilePath = path;
        WINTRUST_DATA trustData{};
        trustData.cbStruct = sizeof(trustData);
        trustData.dwUIChoice = WTD_UI_NONE;
        trustData.fdwRevocationChecks = WTD_REVOKE_WHOLECHAIN;
        trustData.dwUnionChoice = WTD_CHOICE_FILE;
        trustData.pFile = &fileInfo;
        trustData.dwStateAction = WTD_STATEACTION_VERIFY;
        trustData.dwProvFlags = WTD_CACHE_ONLY_URL_RETRIEVAL;
        GUID action = WINTRUST_ACTION_GENERIC_VERIFY_V2;
        LONG status = WinVerifyTrust(nullptr, &action, &trustData);
        trustData.dwStateAction = WTD_STATEACTION_CLOSE;
        WinVerifyTrust(nullptr, &action, &trustData);
        return status;
    }
    HRESULT load_pe_version_info(LPCWSTR path) {
        DWORD ignored=0; DWORD size=GetFileVersionInfoSizeW(path,&ignored);
        if (size && size<=1024*1024) {
            std::vector<BYTE> data(size);
            if (GetFileVersionInfoW(path,0,size,data.data())) {
                add_string_vector(PKEY_Author,version_string(data.data(),L"Author"));
                auto owner = version_string(data.data(),L"Owner");
                if (owner.empty()) owner = version_string(data.data(),L"CompanyName");
                add_string(PKEY_Company,owner);
                add_string(PKEY_TktOwner,owner);
                add_string(PKEY_Title,version_string(data.data(),L"Title"));
                add_string(PKEY_Subject,version_string(data.data(),L"Subject"));
                add_string(PKEY_Copyright,version_string(data.data(),L"LegalCopyright"));
                add_string(PKEY_Comment,version_string(data.data(),L"Comments"));
                add_string(PKEY_TktArchiveId,version_string(data.data(),L"ArchiveID"));
                add_date(PKEY_DateCreated,version_string(data.data(),L"Created"));
                add_date(PKEY_DateModified,version_string(data.data(),L"Modified"));
                auto keywords=version_string(data.data(),L"Keywords");
                if (!keywords.empty()) {
                    std::vector<std::wstring> strings; size_t start=0;
                    while(start<keywords.size()) { size_t end=keywords.find(L';',start); if(end==std::wstring::npos)end=keywords.size(); auto item=keywords.substr(start,end-start); while(!item.empty()&&item.front()==L' ')item.erase(item.begin()); if(!item.empty())strings.push_back(item); start=end+1; }
                    std::vector<PCWSTR> items; for(const auto& item:strings)items.push_back(item.c_str());
                    PROPVARIANT pv; PropVariantInit(&pv);
                    if(!items.empty()&&SUCCEEDED(InitPropVariantFromStringVector(items.data(),(ULONG)items.size(),&pv)))store_value(PKEY_Keywords,pv);
                }
            }
        }
        // Signature and trust are always calculated from the actual PE file,
        // even when VERSIONINFO is absent (for example, a generic installer).
        LONG signatureResult = verify_authenticode(path);
        if (signatureResult == ERROR_SUCCESS) {
            add_string(PKEY_TktSignatureStatus,L"valid");
            add_string(PKEY_TktTrustStatus,L"trusted");
        } else if (signatureResult == TRUST_E_NOSIGNATURE) {
            add_string(PKEY_TktSignatureStatus,L"unsigned");
            add_string(PKEY_TktTrustStatus,L"not_applicable");
        } else if (signatureResult == TRUST_E_BAD_DIGEST) {
            add_string(PKEY_TktSignatureStatus,L"invalid");
            add_string(PKEY_TktTrustStatus,L"untrusted");
        } else if (signatureResult == CERT_E_UNTRUSTEDROOT || signatureResult == CERT_E_CHAINING ||
                   signatureResult == TRUST_E_SUBJECT_NOT_TRUSTED || signatureResult == CERT_E_EXPIRED ||
                   signatureResult == CERT_E_REVOKED || signatureResult == TRUST_E_EXPLICIT_DISTRUST) {
            add_string(PKEY_TktSignatureStatus,L"valid");
            add_string(PKEY_TktTrustStatus,L"untrusted");
        } else if (signatureResult == CRYPT_E_REVOCATION_OFFLINE ||
                   signatureResult == CERT_E_REVOCATION_FAILURE) {
            add_string(PKEY_TktSignatureStatus,L"valid");
            add_string(PKEY_TktTrustStatus,L"unknown");
        } else {
            add_string(PKEY_TktSignatureStatus,L"unknown");
            add_string(PKEY_TktTrustStatus,L"unknown");
        }
        return values.empty()?HRESULT_FROM_WIN32(ERROR_NOT_FOUND):S_OK;
    }

    HRESULT parse_metadata(const std::string& json, bool applySignatureTrust = true) {
        try {
            static thread_local bool winrtInitialized = false;
            if (!winrtInitialized) { winrt::init_apartment(winrt::apartment_type::single_threaded); winrtInitialized = true; }
            auto obj = winrt::Windows::Data::Json::JsonObject::Parse(winrt::hstring(widen(json).c_str()));
            add_string_vector(PKEY_Author, json_string(obj,L"author"));
            add_string(PKEY_Company, json_string(obj,L"owner"));
            add_string(PKEY_TktOwner, json_string(obj,L"owner"));
            add_string(PKEY_Title, json_string(obj,L"title"));
            add_string(PKEY_Subject, json_string(obj,L"subject"));
            add_string(PKEY_Copyright, json_string(obj,L"copyright"));
            add_string(PKEY_Comment, json_string(obj,L"subject"));
            add_string(PKEY_TktArchiveId, json_string(obj,L"archive_id"));
            add_date(PKEY_DateCreated, json_string(obj,L"created"));
            add_date(PKEY_DateModified, json_string(obj,L"modified"));
            if (applySignatureTrust) {
                std::wstring declaredSignatureStatus = L"unsigned";
                if (obj.HasKey(L"signature")) {
                    auto sig = obj.GetNamedObject(L"signature");
                    declaredSignatureStatus = json_string(sig,L"status");
                }
                // The Shell handler cannot verify TKT Ed25519 from untrusted JSON.
                add_string(PKEY_TktSignatureStatus,
                    (declaredSignatureStatus.empty() || declaredSignatureStatus == L"unsigned") ? L"unsigned" : L"present-unverified");
                add_string(PKEY_TktTrustStatus,
                    (declaredSignatureStatus == L"unsigned") ? L"not_applicable" : L"unknown");
            }
            if (obj.HasKey(L"keywords")) {
                auto arr = obj.GetNamedArray(L"keywords");
                std::vector<PCWSTR> items;
                std::vector<std::wstring> strings;
                for (auto const& item : arr) if (item.ValueType()==winrt::Windows::Data::Json::JsonValueType::String) strings.emplace_back(item.GetString().c_str());
                for (auto const& item : strings) items.push_back(item.c_str());
                PROPVARIANT pv; PropVariantInit(&pv);
                if (!items.empty() && SUCCEEDED(InitPropVariantFromStringVector(items.data(), (ULONG)items.size(), &pv))) store_value(PKEY_Keywords,pv);
            }
            return S_OK;
        } catch (...) { return HRESULT_FROM_WIN32(ERROR_INVALID_DATA); }
    }
    HRESULT load_sidecar_metadata(LPCWSTR path, bool applySignatureTrust) {
        std::wstring sidecar(path);
        sidecar += L".metadata.json";
        HANDLE file = CreateFileW(sidecar.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                                  nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (file == INVALID_HANDLE_VALUE) return HRESULT_FROM_WIN32(GetLastError());
        LARGE_INTEGER size{};
        if (!GetFileSizeEx(file, &size) || size.QuadPart <= 0 || size.QuadPart > 65536) {
            CloseHandle(file); return HRESULT_FROM_WIN32(ERROR_FILE_TOO_LARGE);
        }
        std::string json((size_t)size.QuadPart, '\0');
        DWORD read = 0;
        BOOL ok = ReadFile(file, json.data(), (DWORD)json.size(), &read, nullptr);
        CloseHandle(file);
        if (!ok || read != json.size()) return HRESULT_FROM_WIN32(ERROR_READ_FAULT);
        return parse_metadata(json, applySignatureTrust);
    }

protected:
    HRESULT initialize_script_stream(IStream* stream) {
        if (!stream) return E_POINTER;
        STATSTG stat{};
        HRESULT hr = stream->Stat(&stat, STATFLAG_DEFAULT);
        if (FAILED(hr) || !stat.pwcsName) return FAILED(hr) ? hr : HRESULT_FROM_WIN32(ERROR_INVALID_NAME);
        std::wstring path(stat.pwcsName);
        CoTaskMemFree(stat.pwcsName);
        auto dot = path.find_last_of(L'.');
        std::wstring suffix = dot == std::wstring::npos ? L"" : path.substr(dot);
        if (_wcsicmp(suffix.c_str(),L".exe")==0 || _wcsicmp(suffix.c_str(),L".dll")==0)
            return TktHandler::Initialize(path.c_str(), 0);
        return load_sidecar_metadata(path.c_str(), true);
    }

public:
    TktHandler() { InterlockedIncrement(&g_objects); }
    virtual ~TktHandler() {
        for (auto& item : values) PropVariantClear(&item.second);
        InterlockedDecrement(&g_objects);
    }
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER; *ppv=nullptr;
        if (riid==IID_IUnknown || riid==IID_IInitializeWithStream) *ppv=static_cast<IInitializeWithStream*>(this);
        else if (riid==IID_IInitializeWithFile) *ppv=static_cast<IInitializeWithFile*>(this);
        else if (riid==IID_IPropertyStore) *ppv=static_cast<IPropertyStore*>(this);
        else return E_NOINTERFACE;
        AddRef(); return S_OK;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return InterlockedIncrement((LONG*)&refs); }
    ULONG STDMETHODCALLTYPE Release() override { ULONG n=InterlockedDecrement((LONG*)&refs); if(!n) delete this; return n; }
    HRESULT STDMETHODCALLTYPE Initialize(IStream* stream, DWORD) override {
        if (initialized) return HRESULT_FROM_WIN32(ERROR_ALREADY_INITIALIZED);
        if (!stream) return E_POINTER;
        initialized=true;
        LARGE_INTEGER zero{}; if (FAILED(stream->Seek(zero,STREAM_SEEK_SET,nullptr))) return E_FAIL;
        BYTE magic[13]{};
        if (!read_exact(stream, magic, sizeof(magic))) return HRESULT_FROM_WIN32(ERROR_INVALID_DATA);
        const char encryptedMagic[] = "IRA-TKT-ENC1\n";
        if (memcmp(magic, encryptedMagic, 13) == 0) {
            BYTE lengthBytes[4]{};
            if (!read_exact(stream, lengthBytes, 4)) return HRESULT_FROM_WIN32(ERROR_INVALID_DATA);
            uint32_t length = ((uint32_t)lengthBytes[0]<<24) | ((uint32_t)lengthBytes[1]<<16) | ((uint32_t)lengthBytes[2]<<8) | lengthBytes[3];
            if (length == 0 || length > 4096) return HRESULT_FROM_WIN32(ERROR_INVALID_DATA);
            std::string headerJson(length, '\0');
            if (!read_exact(stream, headerJson.data(), length)) return HRESULT_FROM_WIN32(ERROR_INVALID_DATA);
            try {
                auto headerObject = winrt::Windows::Data::Json::JsonObject::Parse(winrt::hstring(widen(headerJson).c_str()));
                if (!headerObject.HasKey(L"public_metadata")) return HRESULT_FROM_WIN32(ERROR_INVALID_DATA);
                auto publicMetadata = headerObject.GetNamedObject(L"public_metadata");
                return parse_metadata(winrt::to_string(publicMetadata.Stringify()));
            } catch (...) { return HRESULT_FROM_WIN32(ERROR_INVALID_DATA); }
        }
        LARGE_INTEGER rewind{}; rewind.QuadPart = 0;
        if (FAILED(stream->Seek(rewind, STREAM_SEEK_SET, nullptr))) return E_FAIL;
        BYTE header[30]{};
        if (!read_exact(stream,header,sizeof(header)) || u32(header)!=0x04034b50) return HRESULT_FROM_WIN32(ERROR_INVALID_DATA);
        uint16_t method=u16(header+8), name_len=u16(header+26), extra_len=u16(header+28);
        uint32_t compressed=u32(header+18), uncompressed=u32(header+22);
        if (method!=0 || compressed!=uncompressed || compressed>65536 || name_len==0 || name_len>256) return HRESULT_FROM_WIN32(ERROR_INVALID_DATA);
        std::string name(name_len,'\0');
        if (!read_exact(stream,name.data(),name_len) || name!="metadata.json") return HRESULT_FROM_WIN32(ERROR_INVALID_DATA);
        if (extra_len) { LARGE_INTEGER move{}; move.QuadPart=extra_len; if(FAILED(stream->Seek(move,STREAM_SEEK_CUR,nullptr))) return E_FAIL; }
        std::string json(uncompressed,'\0');
        if (!read_exact(stream,json.data(),uncompressed)) return HRESULT_FROM_WIN32(ERROR_HANDLE_EOF);
        return parse_metadata(json);
    }
    HRESULT STDMETHODCALLTYPE Initialize(LPCWSTR path, DWORD) override {
        if (initialized) return HRESULT_FROM_WIN32(ERROR_ALREADY_INITIALIZED);
        if (!path) return E_POINTER;
        initialized = true;
        std::wstring extension(path);
        auto dot = extension.find_last_of(L'.');
        std::wstring suffix = dot == std::wstring::npos ? L"" : extension.substr(dot);
        if (_wcsicmp(suffix.c_str(),L".exe")==0 || _wcsicmp(suffix.c_str(),L".dll")==0) {
            // Sidecars provide missing installer identity fields only. Signature
            // and trust values are always overwritten by live WinVerifyTrust.
            HRESULT peResult = load_pe_version_info(path);
            HRESULT sidecarResult = load_sidecar_metadata(path, false);
            return SUCCEEDED(peResult) ? peResult : sidecarResult;
        }
        HRESULT sidecarResult = load_sidecar_metadata(path, true);
        if (FAILED(sidecarResult)) return load_pe_version_info(path);
        return sidecarResult;
    }
    HRESULT STDMETHODCALLTYPE GetCount(DWORD* count) override { if(!count)return E_POINTER; *count=(DWORD)values.size(); return S_OK; }
    HRESULT STDMETHODCALLTYPE GetAt(DWORD i, PROPERTYKEY* key) override { if(!key)return E_POINTER; if(i>=values.size())return E_INVALIDARG; *key=values[i].first; return S_OK; }
    HRESULT STDMETHODCALLTYPE GetValue(REFPROPERTYKEY key, PROPVARIANT* pv) override {
        if(!pv)return E_POINTER; PropVariantInit(pv);
        for(auto& item:values) if(IsEqualPropertyKey(item.first,key)) return PropVariantCopy(pv,&item.second);
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE SetValue(REFPROPERTYKEY, REFPROPVARIANT) override { return STG_E_ACCESSDENIED; }
    HRESULT STDMETHODCALLTYPE Commit() override { return S_OK; }
};

class TktScriptHandler final : public TktHandler {
public:
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (riid == IID_IUnknown || riid == IID_IInitializeWithStream)
            *ppv = static_cast<IInitializeWithStream*>(this);
        else if (riid == IID_IInitializeWithFile)
            *ppv = static_cast<IInitializeWithFile*>(this);
        else if (riid == IID_IPropertyStore)
            *ppv = static_cast<IPropertyStore*>(this);
        else return E_NOINTERFACE;
        AddRef();
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE Initialize(IStream* stream, DWORD) override {
        return initialize_script_stream(stream);
    }
};

class Factory final : public IClassFactory {
    ULONG refs=1;
    bool scriptHandler=false;
public:
    explicit Factory(bool script) : scriptHandler(script) { InterlockedIncrement(&g_objects); }
    ~Factory() { InterlockedDecrement(&g_objects); }
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if(!ppv)return E_POINTER; *ppv=nullptr;
        if(riid==IID_IUnknown || riid==IID_IClassFactory)*ppv=this; else return E_NOINTERFACE;
        AddRef(); return S_OK;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return InterlockedIncrement((LONG*)&refs); }
    ULONG STDMETHODCALLTYPE Release() override { ULONG n=InterlockedDecrement((LONG*)&refs); if(!n)delete this; return n; }
    HRESULT STDMETHODCALLTYPE CreateInstance(IUnknown* outer, REFIID riid, void** ppv) override {
        if(outer)return CLASS_E_NOAGGREGATION;
        TktHandler* h = scriptHandler ? static_cast<TktHandler*>(new(std::nothrow) TktScriptHandler()) : new(std::nothrow) TktHandler(); if(!h)return E_OUTOFMEMORY;
        HRESULT hr=h->QueryInterface(riid,ppv); h->Release(); return hr;
    }
    HRESULT STDMETHODCALLTYPE LockServer(BOOL lock) override { if(lock)InterlockedIncrement(&g_locks); else InterlockedDecrement(&g_locks); return S_OK; }
};

extern "C" BOOL WINAPI DllMain(HINSTANCE h, DWORD reason, LPVOID) { if(reason==DLL_PROCESS_ATTACH){g_module=h; DisableThreadLibraryCalls(h);} return TRUE; }
STDAPI DllGetClassObject(REFCLSID clsid, REFIID iid, void** ppv) {
    if(clsid!=CLSID_TktPropertyHandler && clsid!=CLSID_TktScriptPropertyHandler)return CLASS_E_CLASSNOTAVAILABLE;
    auto* f=new(std::nothrow) Factory(clsid==CLSID_TktScriptPropertyHandler); if(!f)return E_OUTOFMEMORY;
    HRESULT hr=f->QueryInterface(iid,ppv); f->Release(); return hr;
}
STDAPI DllCanUnloadNow() { return (g_objects==0 && g_locks==0)?S_OK:S_FALSE; }

static HRESULT set_reg(HKEY root,const std::wstring& path,const std::wstring& name,const std::wstring& value);
static HRESULT set_reg_if_empty(HKEY root,const std::wstring& path,const std::wstring& value) {
    HKEY key=nullptr;
    LONG open=RegOpenKeyExW(root,path.c_str(),0,KEY_QUERY_VALUE|KEY_SET_VALUE,&key);
    if(open==ERROR_SUCCESS) {
        wchar_t existing[512]{}; DWORD bytes=sizeof(existing), type=0;
        LONG query=RegQueryValueExW(key,nullptr,nullptr,&type,(BYTE*)existing,&bytes);
        RegCloseKey(key);
        if(query==ERROR_SUCCESS && type==REG_SZ) return _wcsicmp(existing,value.c_str())==0 ? S_OK : S_FALSE;
    }
    return set_reg(root,path,L"",value);
}
static void delete_reg_if_matches(HKEY root,const std::wstring& path,const std::wstring& expected) {
    HKEY key=nullptr;
    if(RegOpenKeyExW(root,path.c_str(),0,KEY_QUERY_VALUE|KEY_SET_VALUE,&key)!=ERROR_SUCCESS)return;
    wchar_t existing[512]{}; DWORD bytes=sizeof(existing), type=0;
    LONG query=RegQueryValueExW(key,nullptr,nullptr,&type,(BYTE*)existing,&bytes);
    if(query==ERROR_SUCCESS && type==REG_SZ && _wcsicmp(existing,expected.c_str())==0) RegDeleteValueW(key,nullptr);
    RegCloseKey(key);
}
static HRESULT set_reg(HKEY root,const std::wstring& path,const std::wstring& name,const std::wstring& value) {
    HKEY key=nullptr; if(RegCreateKeyExW(root,path.c_str(),0,nullptr,0,KEY_WRITE,nullptr,&key,nullptr)!=ERROR_SUCCESS)return E_FAIL;
    LONG rc=RegSetValueExW(key,name.empty()?nullptr:name.c_str(),0,REG_SZ,(const BYTE*)value.c_str(),(DWORD)((value.size()+1)*sizeof(wchar_t)));
    RegCloseKey(key); return rc==ERROR_SUCCESS?S_OK:E_FAIL;
}
STDAPI DllRegisterServer() {
    wchar_t module[MAX_PATH]; if(!GetModuleFileNameW(g_module,module,MAX_PATH))return HRESULT_FROM_WIN32(GetLastError());
    const std::wstring tktClsid=L"{8D56B2A1-74F3-4C1A-9B81-5D42910A7731}";
    const std::wstring scriptClsid=L"{9F6A3D2E-41C7-4B55-8E32-732A194F6011}";
    auto registerClass = [&](HKEY root, const std::wstring& clsid, const std::wstring& label) -> HRESULT {
        std::wstring base=L"Software\\Classes\\CLSID\\"+clsid;
        HRESULT result=set_reg(root,base,L"",label); if(FAILED(result))return result;
        if(FAILED(result=set_reg(root,base+L"\\InprocServer32",L"",module)))return result;
        return set_reg(root,base+L"\\InprocServer32",L"ThreadingModel",L"Apartment");
    };
    // Only the .tkt handler is machine-wide. The unrelated source-artifact
    // metadata handler remains per-user and must not hijack other file types.
    std::wstring tktPropertyKey=L"Software\\Microsoft\\Windows\\CurrentVersion\\PropertySystem\\PropertyHandlers\\.tkt";
    bool tktMachineRegistered=false;
    HKEY existingHandler=nullptr;
    if(RegOpenKeyExW(HKEY_LOCAL_MACHINE,tktPropertyKey.c_str(),0,KEY_QUERY_VALUE,&existingHandler)==ERROR_SUCCESS) {
        wchar_t existingClsid[128]{}; DWORD bytes=sizeof(existingClsid), type=0;
        LONG query=RegQueryValueExW(existingHandler,nullptr,nullptr,&type,(BYTE*)existingClsid,&bytes);
        RegCloseKey(existingHandler);
        tktMachineRegistered=query==ERROR_SUCCESS && type==REG_SZ && _wcsicmp(existingClsid,tktClsid.c_str())==0;
    }
    HRESULT hr=S_OK;
    if(!tktMachineRegistered) {
        hr=registerClass(HKEY_LOCAL_MACHINE,tktClsid,L"TKT Backup Property Handler");
        if(FAILED(hr))return hr;
    }
    if(FAILED(hr=registerClass(HKEY_CURRENT_USER,scriptClsid,L"First-party Script Metadata Property Handler")))return hr;
    const wchar_t* tktExtensions[] = {L".tkt"};
    const wchar_t* scriptExtensions[] = {L".exe", L".dll", L".apk", L".py", L".ps1", L".psm1", L".bat", L".cmd", L".sh", L".kt", L".kts", L".cpp", L".h", L".hpp", L".c", L".cs", L".js", L".ts", L".xml", L".gradle", L".yml", L".yaml", L".toml", L".ini", L".cfg", L".properties", L".iss", L".def", L".rc", L".md", L".html", L".css", L".java", L".go", L".rs", L".rb", L".php", L".sql", L".swift", L".lua", L".dart", L".vue", L".svelte", L".jsx", L".tsx", L".json", L".patch", L".diff", L".lock"};
    auto registerExtensions = [&](HKEY root, const wchar_t** extensions, size_t count,
                                  const std::wstring& clsid, bool propertySystem) -> HRESULT {
        for (size_t i=0;i<count;i++) {
            const std::wstring extension = extensions[i];
            if (propertySystem) {
                // Windows Property System resolves extension handlers from HKLM only.
                std::wstring propertyKey=L"Software\\Microsoft\\Windows\\CurrentVersion\\PropertySystem\\PropertyHandlers\\"+extension;
                HRESULT result=set_reg(HKEY_LOCAL_MACHINE,propertyKey,L"",clsid);
                if (FAILED(result)) return result;
                HKEY verify=nullptr;
                if (RegOpenKeyExW(HKEY_LOCAL_MACHINE,propertyKey.c_str(),0,KEY_QUERY_VALUE,&verify)!=ERROR_SUCCESS)
                    return HRESULT_FROM_WIN32(ERROR_FILE_NOT_FOUND);
                wchar_t actual[128]{}; DWORD bytes=sizeof(actual), type=0;
                LONG query=RegQueryValueExW(verify,nullptr,nullptr,&type,(BYTE*)actual,&bytes);
                RegCloseKey(verify);
                if (query!=ERROR_SUCCESS || type!=REG_SZ || _wcsicmp(actual,clsid.c_str())!=0)
                    return HRESULT_FROM_WIN32(ERROR_INVALID_DATA);
            }
            std::wstring shellKey=L"Software\\Classes\\"+extension+L"\\ShellEx\\{E357FCCD-A995-4576-B01F-234630154E96}";
            HRESULT result=set_reg(root,shellKey,L"",clsid);
            if (FAILED(result)) return result;
        }
        return S_OK;
    };
    if(!tktMachineRegistered && FAILED(hr=registerExtensions(HKEY_LOCAL_MACHINE,tktExtensions,_countof(tktExtensions),tktClsid,true)))return hr;
    if(FAILED(hr=registerExtensions(HKEY_CURRENT_USER,scriptExtensions,_countof(scriptExtensions),scriptClsid,false)))return hr;
    SHChangeNotify(SHCNE_ASSOCCHANGED,SHCNF_IDLIST,nullptr,nullptr);
    return S_OK;
}
STDAPI DllUnregisterServer() {
    const std::wstring tktClsid=L"{8D56B2A1-74F3-4C1A-9B81-5D42910A7731}";
    const std::wstring scriptClsid=L"{9F6A3D2E-41C7-4B55-8E32-732A194F6011}";
    RegDeleteTreeW(HKEY_LOCAL_MACHINE,(L"Software\\Classes\\CLSID\\"+tktClsid).c_str());
    RegDeleteTreeW(HKEY_CURRENT_USER,(L"Software\\Classes\\CLSID\\"+scriptClsid).c_str());
    std::wstring tktPropertyKey=L"Software\\Microsoft\\Windows\\CurrentVersion\\PropertySystem\\PropertyHandlers\\.tkt";
    delete_reg_if_matches(HKEY_LOCAL_MACHINE,tktPropertyKey,tktClsid);
    std::wstring tktShellKey=L"Software\\Classes\\.tkt\\ShellEx\\{E357FCCD-A995-4576-B01F-234630154E96}";
    delete_reg_if_matches(HKEY_LOCAL_MACHINE,tktShellKey,tktClsid);
    const wchar_t* scriptExtensions[] = {L".exe", L".dll", L".apk", L".py", L".ps1", L".psm1", L".bat", L".cmd", L".sh", L".kt", L".kts", L".cpp", L".h", L".hpp", L".c", L".cs", L".js", L".ts", L".xml", L".gradle", L".yml", L".yaml", L".toml", L".ini", L".cfg", L".properties", L".iss", L".def", L".rc", L".md", L".html", L".css", L".java", L".go", L".rs", L".rb", L".php", L".sql", L".swift", L".lua", L".dart", L".vue", L".svelte", L".jsx", L".tsx", L".json", L".patch", L".diff", L".lock"};
    for (const auto* extension : scriptExtensions) {
        std::wstring shellKey=L"Software\\Classes\\"+std::wstring(extension)+L"\\ShellEx\\{E357FCCD-A995-4576-B01F-234630154E96}";
        delete_reg_if_matches(HKEY_CURRENT_USER,shellKey,scriptClsid);
    }
    SHChangeNotify(SHCNE_ASSOCCHANGED,SHCNF_IDLIST,nullptr,nullptr);
    return S_OK;
}