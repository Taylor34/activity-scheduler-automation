# 環境參考

以下為 Windows + BlueStacks 5 的常見預設路徑與參數。**實際值因機器而異，務必自動偵測/調整**，勿寫死。

## 可執行檔與路徑

| 用途 | 路徑 | 備註 |
|------|------|------|
| BlueStacks 播放器 | `C:\Program Files\BlueStacks_nxt\HD-Player.exe` | 啟動：`HD-Player.exe --instance <Name>` |
| 內建 adb（舊，1.0.36） | `C:\Program Files\BlueStacks_nxt\HD-Adb.exe` | 版本太舊，**不優先用** |
| 建議 adb（新，1.0.41） | `C:\Program Files\Unity\Hub\Editor\<版本>\Editor\Data\PlaybackEngines\AndroidPlayer\SDK\platform-tools\adb.exe` | Unity Android SDK 附帶；用 Glob `**/platform-tools/adb.exe` 找 |
| aapt（解析 APK） | `C:\Program Files\BlueStacks_nxt\HD-Aapt.exe` | `dump badging <apk>` |
| 設定檔 | `C:\ProgramData\BlueStacks_nxt\bluestacks.conf` | key=value 文字檔 |
| 服務 | `BlueStacksServices` 進程 | 常駐；實例視窗才是 `HD-Player` |

## 實例與連線參數

| 參數 | 值 | 說明 |
|------|-----|------|
| 實例名 | `Pie64` | Android 9（Pie）64-bit |
| adb 埠 | `5555` | `bst.instance.Pie64.adb_port` / `...status.adb_port` |
| 連線目標 | `-s 127.0.0.1:5555` | 亦會出現 `emulator-5554`（同一 adbd），統一用前者 |
| 螢幕 | 實體 `1600x900`、dpi 240 | 直式 app 下 screencap/tap 用 `900x1600` |
| root | `enable_root_access="0"` | 一般安裝/操作不需 root |

## conf 中需檢查/修改的 key

```
bst.enable_adb_access="1"          ← 必須為 1（預設 0 會造成 error: closed）
bst.enable_adb_remote_access="0"   ← 本機 127.0.0.1 不需要，維持 0 即可
bst.instance.Pie64.adb_port="5555"
bst.instance.Pie64.status.adb_port="5555"
```

## 自動偵測建議（跨機器）

- **adb**：PATH → `**/platform-tools/adb.exe`（Unity/Android SDK）→ `HD-Adb.exe`。以 `adb version` 選 1.0.41 優先。
- **實例名/埠**：從 `bluestacks.conf` 以 `Select-String "adb_port|enable_adb_access"` 動態取得，不要假設一定是 `Pie64`/`5555`。
- **BlueStacks 根目錄**：可能是 `BlueStacks_nxt`（BlueStacks 5）或其他版本目錄名。
