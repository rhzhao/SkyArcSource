import pathlib
p = pathlib.Path('regrade.sh'); s = p.read_text()
old = s[s.index('step() {'):s.index('step planes220')]
new = '''step() { local sname="$1" ok="$2" rc; shift 2; "$@"; rc=$?
         case " ${ok} " in *" ${rc} "*) echo "正常 ${sname} rc=${rc}" >> "$O/status.txt";; *) echo "异常 ${sname} rc=${rc} 预期 ${ok}" >> "$O/status.txt";; esac; }
two() { local name="$1" dir="$2" mode="$3" x; shift 3; local ro=(); for x in "$@"; do [ "$x" = "--package" ] || ro+=("$x"); done
        step "回读-${name}" "0" python3 -B msl219.py check $A "$dir" $mode "${ro[@]}" --json "$O/read-${name}.json" > /dev/null 2>&1
        step "收据-${name}" "0" python3 -B msl219.py check $A "$dir" $mode "$@" --frozen "$O/read-${name}.json" --json "$O/${name}.json" > "$O/${name}.log" 2>&1; }
'''
s = s.replace(old, new)
p.write_text(s)
print('ok')
