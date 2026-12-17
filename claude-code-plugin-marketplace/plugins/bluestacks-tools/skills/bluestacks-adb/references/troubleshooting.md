# 疑難排解

## 1. `error: closed`（頭號問題）

**症狀**：`adb connect` 回 `connected`、`adb devices` 顯示 `device`，但 `adb shell ...` / `adb install` 一律回 `error: closed`（或 `Connect error for write: closed`）。有時剛開機時偶爾一兩個指令會通、之後全掛。

**決策樹：**

1. **先查 `bst.enable_adb_access`（九成是這個）**
   - `bluestacks.conf` 若為 `"0"` → ADB 對外存取被關。banner 交換夠讓 `devices` 顯示 `device`，但任何服務串流（shell/sync/install）會被 adbd 立即關閉。
   - **解法**：關實例 → 備份 conf → 改 `"1"` → 重啟實例。改前要關實例，否則 BlueStacks 結束時會覆寫回你的修改。
2. **多個 adb server 版本衝突**
   - 若系統上有別的 `adb.exe`（Android Studio / scrcpy / 其他模擬器）先在 5037 埠起了 server，你的 client 會連到它、與 guest adbd 協定不合。
   - **解法**：`adb kill-server`＋結束所有 `*adb*` 進程 → 用你選定的那支 adb `start-server`。確認 `Get-NetTCPConnection -LocalPort 5037` 的持有者是你要的 adb。
3. **adb 版本太舊**
   - `HD-Adb.exe` 是 1.0.36。改用 1.0.41（Unity SDK）。實測**非**本症狀主因（主因是第 1 點），但仍建議換。
4. **開機未穩**
   - `getprop sys.boot_completed=1` 後 adbd 仍可能短暫重啟。輪詢「`echo READY` 連續成功 3 次」再往下。

## 2. 「more than one device / emulator」

裝置同時以 `emulator-5554` 與 `127.0.0.1:5555` 出現（同一台 adbd 的兩個 transport）。**所有指令加 `-s 127.0.0.1:5555`** 指定單一目標即可。不必硬去移除另一個 transport。

## 3. `input tap` 點不準 / 座標偏移

- 別用 `wm size`（可能報橫式 `1600x900`）當座標基準。**用 `screencap` 的實際輸出尺寸**（直式常為 `900x1600`），它與 `input tap` 座標系一致、且與截圖像素 1:1。
- 先點一個有明確反饋的元件（例如會關閉的對話框按鈕）驗證座標系，再繼續。

## 4. 中文 / 非 ASCII 輸入

`adb shell input text` 只可靠處理 ASCII。需要中文時：
- 安裝 **ADBKeyBoard**（IME），以 broadcast `ADB_INPUT_TEXT` 送 Unicode；或
- 用剪貼簿：`am broadcast` 設剪貼簿內容後在欄位貼上；或
- 若只是測試帳號，改用 ASCII 值並回報。

## 5. Toast 抓不到

Toast 顯示 2～3 秒。點擊後 **<1 秒**立即 `screencap`；或清空 logcat 後動作、再 `logcat -d` 撈：`NotificationService: Toast already killed. pkg=<pkg>` 證明有彈過，app 自家 tag 常印出實際訊息/結果。

## 6. 安裝失敗碼

| 錯誤 | 原因 / 解法 |
|------|-------------|
| `INSTALL_FAILED_UPDATE_INCOMPATIBLE` | 簽章與已裝版本不符 → 先 `uninstall <pkg>` 再裝 |
| `INSTALL_FAILED_ALREADY_EXISTS` | 未帶 `-r` → 加 `-r` 覆蓋安裝 |
| `INSTALL_FAILED_INSUFFICIENT_STORAGE` | 實例空間不足 → 清理或擴充 |
| `INSTALL_FAILED_NO_MATCHING_ABIS` | APK ABI 與實例不符 → 換相容實例（Pie64 支援 x86/x64/arm/arm64） |
| 安裝中途 `error: closed` | 回第 1 節，八成 `enable_adb_access` 問題 |

## 7. uiautomator dump 失敗 / 空白

- 回 `null root node` 或只有一層 FrameLayout → 當前是 SurfaceView（遊戲畫面），改用視覺座標。
- 偶發 dump 失敗 → 重試；必要時先 `input keyevent 4`（返回）確保不是在動畫過場中。
