#!/bin/sh
# coding-style-checker PostToolUse hook：Edit／Write 到 .cs 檔之後，做機械式的團隊 C# 規範檢查。
# 只檢查能用逐行規則判定、誤判率低的項目；語意層面的規範（成員排序、參數驗證、LINQ 等）由
# csharp-coding-style 技能交給模型自律。找到違規就用 decision=block 把清單回給 Claude 修正。
# 依賴：sh、awk、sed、grep（Git Bash／WSL／macOS 都有）。永遠 exit 0。

INPUT=$(cat)
FILE=$(printf '%s' "$INPUT" | tr -d '\n' | sed -n 's/.*"file_path"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n 1)
case "$FILE" in
  *.cs) ;;
  *) exit 0 ;;
esac
# JSON 裡的 \\ 還原成 \；Windows 路徑轉成 bash 讀得到的形式
FILE=$(printf '%s' "$FILE" | sed 's/\\\\/\\/g')
ORIG="$FILE"
if command -v cygpath >/dev/null 2>&1; then
  FILE=$(cygpath -u "$FILE" 2>/dev/null || printf '%s' "$FILE")
fi
[ -f "$FILE" ] || exit 0

VIOL=$(awk '
function rep(m) { n++; out = out "行 " NR "：" m "\n" }
{
  sub(/\r$/, "")
  line = $0
  t = line; sub(/^[ \t]+/, "", t)
  if (t ~ /^\/\//) next                                   # 純註解行不檢查

  if (line ~ /^[ \t]*\t/) rep("縮排用了 Tab，規範是 4 個空格")
  if (length(line) > 160) rep("超過 160 字元")

  # const 要 ALL_CAPS
  if (line ~ /(^|[^A-Za-z0-9_])const[ \t]+[A-Za-z_][A-Za-z0-9_<>\[\],.]*[ \t]+[A-Za-z_][A-Za-z0-9_]*[ \t]*=/) {
    name = line
    sub(/.*(^|[^A-Za-z0-9_])const[ \t]+[A-Za-z_][A-Za-z0-9_<>\[\],.]*[ \t]+/, "", name)
    sub(/[ \t]*=.*/, "", name)
    if (name !~ /^[A-Z][A-Z0-9_]*$/) rep("const 名稱要 ALL_CAPS：" name)
  }

  # private／protected／internal 欄位要 camelCase、不加底線（排除 const、方法、屬性）
  if (line ~ /^[ \t]*(private|protected|internal|protected internal)[ \t]+/ && line !~ /(^|[^A-Za-z0-9_])const([^A-Za-z0-9_]|$)/) {
    head = line; sub(/[=;].*/, "", head)
    if (head !~ /[({]/ && head ~ /[ \t][A-Za-z_][A-Za-z0-9_]*[ \t]*$/) {
      name = head; sub(/[ \t]*$/, "", name); sub(/.*[ \t]/, "", name)
      if (name ~ /^_/) rep("私有欄位不要底線前綴：" name)
      else if (name ~ /^[A-Z]/) rep("private／protected／internal 欄位要 camelCase：" name)
    }
  }

  # int／float／bool 不用 var
  if (line ~ /(^|[^A-Za-z0-9_])var[ \t]+[A-Za-z_][A-Za-z0-9_]*[ \t]*=[ \t]*(-?[0-9]|true([^A-Za-z0-9_]|$)|false([^A-Za-z0-9_]|$))/) rep("基本型別不要用 var，寫明 int／float／bool")

  # 類別、方法等宣告的左大括號要換行（K&R 視為違規；單行宣告與初始器不算）
  if (line ~ /^[ \t]*(public|private|protected|internal|static|abstract|sealed|partial|namespace|class|struct|interface|enum)([ \t]|$)/ && line ~ /\{[ \t]*$/ && line !~ /\}/ && line !~ /=[ \t]*(new([^A-Za-z0-9_]|$)|\{)/ && line !~ /=>/) rep("宣告的左大括號要換到下一行")

  # Attribute 各自一行，後面不接宣告或另一個 Attribute
  if (t ~ /^\[[^\]]+\][ \t]*[^ \t\/]/) rep("Attribute 要各自獨立一行，後面不要接宣告")

  # enum 成員要寫明整數值
  if (line ~ /(^|[^A-Za-z0-9_])enum[ \t]+[A-Za-z_][A-Za-z0-9_]*/) { in_enum = 1; depth = 0 }
  if (in_enum) {
    if (line ~ /\{/) depth++
    if (line ~ /\}/) { depth--; if (depth <= 0) in_enum = 0 }
    else if (depth >= 1) {
      m = t; sub(/[ \t]*\/\/.*$/, "", m); sub(/[ \t]*,[ \t]*$/, "", m)
      if (m ~ /^[A-Za-z_][A-Za-z0-9_]*$/) rep("enum 成員要寫明整數值：" m)
    }
  }
}
END { printf "%s", out }
' "$FILE")

[ -n "$VIOL" ] || exit 0

COUNT=$(printf '%s\n' "$VIOL" | grep -c '^行 ')
ESC_FILE=$(printf '%s' "$ORIG" | sed 's/\\/\\\\/g; s/"/\\"/g')
ESC_VIOL=$(printf '%s\n' "$VIOL" | sed 's/\\/\\\\/g; s/"/\\"/g' | awk '{ printf "%s\\n", $0 }')
printf '{"decision":"block","reason":"coding-style-checker：%s 有 %s 處不符合團隊 C# 規範，請立刻修正再繼續。這是機械式檢查，若某項是誤判（例如字串內容），在回覆裡說明即可。完整規範見 skill coding-style-checker:csharp-coding-style。\\n%s","systemMessage":"coding-style-checker：%s 有 %s 處 C# 規範問題，已要求 Claude 修正"}\n' "$ESC_FILE" "$COUNT" "$ESC_VIOL" "$ESC_FILE" "$COUNT"
exit 0
