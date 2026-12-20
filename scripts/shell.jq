def literal:
  [.Parts[]? |
    if .Type == "Lit" and (.Value | test("[\\\\*?\\[{}]") | not) then .Value
    elif .Type == "SglQuoted" and (.Dollar | not) then (.Value // "")
    elif .Type == "DblQuoted" and (.Dollar | not) then literal
    else null end
  ] | if any(. == null) then null else join("") end;

def permitted:
  [.Args[]? | literal] as $args |
  ($args[0] // "" | split("/") | last // "" | ascii_downcase) as $name |
  ($name | length > 0) and
  (["eval","exec","command","env","xargs","sh","bash","dash","zsh","fish","ksh"] | index($name) == null) and
  all($excluded[];
    . as $pattern |
    ($pattern | rtrimstr("*") | rtrimstr(" ") | split(" ")) as $words |
    if ($words | length) == 1 then
      if $pattern | endswith(" *") then $name != $words[0]
      else ($name | startswith($words[0]) | not) end
    elif $name != $words[0] then true
    elif ($args[1] // "" | startswith("-")) then
      all($args[2:][]; . != null and (ascii_downcase | startswith($words[1]) | not))
    else
      $args[1:($words | length)] as $tail |
      all($tail[]; . != null) and
      (([$name] + $tail | join(" ") | ascii_downcase) as $prefix |
        if $pattern | endswith(" *") then $prefix != ($words | join(" "))
        else ($prefix | startswith($words | join(" ")) | not) end)
    end);

select(type == "object") |
select((.Type == "File" or (has("Type") | not)) and (.Stmts | type == "array")) |
[.. | objects | .Cmd? // empty] as $commands |
select(any($commands[]; .Type == "CallExpr")) |
select(all($commands[];
  if .Type == "CallExpr" then permitted
  else .Type == "BinaryCmd" or .Type == "Subshell" end))
