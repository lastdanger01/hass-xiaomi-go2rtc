# Xiaomi go2rtc for Home Assistant

把小米／米家攝影機匯入 Home Assistant。

這不是重寫 go2rtc 裡的小米協定，而是**把已經存在的 go2rtc 能力包成一個 Home Assistant 整合**：
讓你在 HA 裡點幾下，就把小米帳號底下的相機變成 HA 的 camera entity。

## 為什麼是這個設計

**這個整合不存任何小米憑據。**

小米帳號、密碼、pass token 全部由 go2rtc 保管。整合只跟 go2rtc 的 API 說話：

- `GET /api/xiaomi` → 問 go2rtc 有哪些小米帳號
- `GET /api/xiaomi?id=<user>&region=<region>` → 問這台相機的 IP、did、model、MAC
- `POST /api/xiaomi` → 需要時請 go2rtc 幫忙登入小米

好處很實際：

- HA 的 config entry 與備份裡沒有小米 token
- 換 HA 時只要把 go2rtc 一起搬過去就行，帳號不用重新登入
- 整合本身沒有秘密，也就沒有秘密會外洩

## 前提條件

1. **Home Assistant 2025.1 以上**
2. **一個 go2rtc 實例**，而且它知道你的小米帳號
   - 官方 add-on：<https://github.com/AlexxIT/go2rtc>
   - 這個 add-on **自帶小米協定支援**（go2rtc ≥ v1.9.13），不需要自己編譯
3. HA 能連到 go2rtc 的 API（預設 `http://<主機>:1984`）與 RTSP（預設 `rtsp://<主機>:8554`）

> 如果你的 HA 與 go2rtc 在同一台主機上，用 `http://localhost:1984` 與
> `rtsp://localhost:8554` 即可。

## 安裝

### 透過 HACS

1. 在 HACS 的「整合」分頁搜尋 **Xiaomi go2rtc**
2. 下載
3. **重新啟動 Home Assistant**
4. 到「設定 → 整合 → 新增整合」，搜尋 **Xiaomi go2rtc**

### 手動

把 `custom_components/xiaomi_go2rtc` 複製到 HA 的 `config/custom_components/` 下，
然後重新啟動 Home Assistant。

## 設定流程

1. **連到 go2rtc**
   填 go2rtc 的 API 位址與小米雲端區域。

   | 區域 | 說明 |
   |---|---|
   | `cn` | 中國 |
   | `de` | 德國 |
   | `i2` | 印度 |
   | `ru` | 俄羅斯 |
   | `sg` | 新加坡 |
   | `us` | 美國 |
   | 留空 | 預設 `api.io.mi.com` |

2. **登入小米帳號**
   **只有 go2rtc 還沒登入時才會出現這一步。**

   密碼直接送到 go2rtc 自己的登入端點，**不會存進 Home Assistant**。

   小米可能要求：
   - **圖形驗證碼** → 流程會顯示驗證碼圖片，輸入後繼續
   - **手機或 Email 驗證碼** → 流程會告訴你驗證碼要送到哪裡

   > 驗證碼流程只能走一次一輪：go2rtc 的登入狀態存在它的行程記憶體裡，
   > 重新啟動 go2rtc 就會需要從頭登入。

3. **選相機**
   勾選要匯入的相機，可以複選。預設全部勾選，存檔。

   > 想改選取結果：設定 → 整合 → Xiaomi go2rtc → **設定** → 「選相機」。

## 匯入之後

- 每台相機變成一個 `camera.*` entity
- 走 **WebRTC**（瀏覽器直接看，延遲低）
- 同時提供 **RTSP** 串流來源，HLS 或其他系統可以接
- 相機的 IP、did、model、MAC 都放在 entity attributes 裡

### 串流名稱

串流名稱由「前綴」＋「相機的 `did`」組成，例如 `xiaomi_cam259917631`。
前綴可以在設定選項裡改。

用 `did` 而不是 IP，是因為相機的 IP 會變，`did` 不會。

**如果 go2rtc 已經有這台相機的串流，整合會直接沿用**，不會覆寫來源、
也不會另外建立一條直連。整合是按 `did` 去找既有串流的，所以你的
`xiaomi_cam158`、`xiaomi_cam161` 這種既有命名不會被改掉。

## 多台 Home Assistant 要顯示同一台相機

小米相機**同時只容一個 P2P 直連**。第二台 Home Assistant 如果自己也去直連相機，
兩邊會互踢，畫面斷斷續續。

正確做法是：**一台 go2rtc 當唯一的直連 owner，其他 Home Assistant 走 RTSP 讀它。**

這時第二台 Home Assistant 請開啟**唯讀模式**（設定流程第一頁的
「唯讀模式（不直連相機）」）：

- **不連小米雲端**，不需要小米帳號，也不需要密碼
- **不建立、不刪除任何 go2rtc 串流**，只讀已經存在的
- 設定流程會列出 go2rtc 現有的小米串流，勾選要顯示的即可

唯讀模式下，HA 的 WebRTC 仍然走 go2rtc 的 WebSocket API，
所以畫面與一般模式一樣，不會降級成 HLS。

> 唯讀模式的存在是為了讓第二台 HA「安全地存在」。
> 沒有它，第二台 HA 會嘗試對相機建立直連，違反上面的單一直連限制。

## 已知限制

- **這個整合不解決簽章過期。** 小米的 P2P 簽章會過期（實測約 2 小時）。
  go2rtc 每次 dial 都會重新向雲端要簽章，所以只要有外網就沒問題；
  沒有外網時請搭配
  [`xiaomi-go2rtc-offline`](https://github.com/lastdanger01/xiaomi-go2rtc-offline)
  的簽章刷新工具。
- **一台相機同時只容一個 P2P producer。** 如果另一台 go2rtc 也在直連同一台相機，
  兩邊會互踢。請指定一台 go2rtc 當唯一的直連 owner，其他台只讀它的 RTSP。
  對多台 Home Assistant 的情況，請用**唯讀模式**。
- **部分小米機型原生是 H.265。** 瀏覽器多半不支援，需要在 go2rtc 端另外加
  H.264 轉碼串流。
- **對講（backchannel）視機型而定**，而且上游 go2rtc 在 PCMA/16000 的相機上有
  已知崩潰 bug。推送音訊前請先確認你的機型。

## 開發

```bash
python3 -m venv .venv
.venv/bin/pip install pytest pytest-asyncio pytest-homeassistant-custom-component aiohttp av
.venv/bin/python -m pytest
```

## 授權

MIT
