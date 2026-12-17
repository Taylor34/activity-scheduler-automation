#!/bin/sh
# coding-style-checker SessionStart hook：專案裡有 .cs 檔才印提醒，其他專案不打擾。
# stdout 會直接進入 Claude 的 context。永遠 exit 0。

if git ls-files -- '*.cs' 2>/dev/null | head -n 1 | grep -q .; then
  :
elif find . -maxdepth 4 -name '*.cs' -print 2>/dev/null | head -n 1 | grep -q .; then
  :
else
  exit 0
fi

cat <<'EOF'
coding-style-checker：這個專案有 C# 程式碼。寫或改任何 .cs 之前，先用 Skill 工具載入 coding-style-checker:csharp-coding-style 讀完整規範。最常違反的幾條：
- 縮排 4 個空格；每行最多 160 字元
- private／protected／internal 欄位 camelCase、不加底線前綴；const 用 ALL_CAPS；public 成員 PascalCase；縮寫當一個單字（PlayerId、HttpRequest）
- 類別與方法的左大括號換行；Attribute 各自獨立一行；enum 成員要寫明整數值，最後一個也要加逗號
- int／float／bool 不用 var；委派用 ?.Invoke()；public 方法開頭先驗證參數，失敗就 LogError 後 return
每次 Edit／Write .cs 之後，hook 會做機械式檢查，違規會回報給你，請立刻修正。
EOF
exit 0
