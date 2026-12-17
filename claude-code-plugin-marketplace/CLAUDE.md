# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Team Marketplace 是團隊共用的 Claude Code 插件市集（plugin marketplace），託管於團隊自架 GitLab。

## 操作說明

詳細的安裝步驟與專案結構請參閱 [README.md](README.md)。

## Git Configuration

- **Main branch:** main
- **Development branch:** Dev
- **Remote:** ssh://git@git.example.com/team/team_marketplace.git

## Development Rules

- 新增 plugin 至 marketplace 時，必須同步更新 [README.md](README.md) 中的相關說明。
- **禁止直接修改本地 cache 中的檔案**（如 `~/.claude/plugins/cache/`）。所有對 marketplace plugin（skill、MCP 等）的修改，必須在 repo 原始路徑（如 `plugins/` 目錄）下進行，確保變更能被 git 追蹤。
- **Plugin 修改或新增時，必須同步更新版本號**：包含 plugin 自身的 `plugin.json` 及 marketplace 的 `marketplace.json`。plugin 的 update tool 透過版本號偵測異動，未更新版本號將導致變更無法被偵測到。
- **專案分類靠 bundle，不靠資料夾**：`plugins/` 維持扁平。bundle 是只有 `plugin.json`、用 `dependencies` 列出一組 plugin 的 plugin；裝它整組會裝在使用者選的同一個範圍。`team-common-bundle` 放共用的（裝全域），每個專案一個 `<專案代號>-bundle` 只放該專案專用的（在該專案裡裝，project scope）。新增或移除 plugin 時，要決定它屬於哪個 bundle，改該 bundle 的 `dependencies` 並升 bundle 版本號（`plugin.json` 與 `marketplace.json` 都要）。例外：`projb-bundle` 是主機專用（PROJB 測試機），裝在主機的 user scope，不裝進 GameServer 專案——裡面的 `projb-noncli-guard` 要對主機上所有來源的 session 生效，而且不該被帶到開發機。
- **專案專用的 plugin**（寫死了某專案的伺服器、GM 指令、資料 ID 或路徑）：`plugin.json` 與 `marketplace.json` 的 `description` 開頭加 `[<專案代號> 專用]`（例如 `[proja 專用]`）。
