---
feature: <功能代號或名稱，例如 login、beauty-recruit、activity-37001>
kind: proto | activity
triggers: [<使用者可能怎麼說，例如 "測登入", "驗招募夥伴">]
---

# <功能名稱> 測試流程

> 這是「測試流程」範本。企劃複製這份、改成某個功能怎麼驗，存成 `flows/<功能>.md`，commit 進 git。
> AI 會照這份一步步跑，所以步驟要具體、判定要明確。一個功能一份。

## 要驗什麼

一兩句講這個功能正常的話應該發生什麼。

## 前置

- 用哪個測試帳號、要不要先 GM 墊資源／等級／解鎖。
- `kind: activity` 的話，寫要驗哪個活動 ID、哪些內容 type。

## 步驟

照順序寫，每步講清楚「用什麼工具、送什麼、看什麼」：

1. 例：`protobuftester` 連測試帳號。
2. 例：送 `LoginReq`，看 `LoginAck` 的 `code` 是不是 0。
3. 例：送 `BeautyRecruitReq`，查回應的 `beauty_id` 有沒有進 `BeautyListNtf`，且資源有扣。

（`kind: activity` 的流程通常不用自己寫這些，交給容器，照 `activity.md` 跑即可；這裡只補「這個活動特別要看什麼」。）

## 判定

- **過（pass）**：列出要同時成立的條件。
- **部分（partial）**：哪種情況算部分，為什麼。
- **沒過（fail）**：哪種情況算沒過。

## 備註

Server 端的計算（獎勵數值、機率等）由 server 控制，這裡只寫 client 看得到、驗得到的。
