# build -> installer (runs check) -> arc1_put (program, installer report) -> run_report: deploy.sh <build.py> <out folder> <PROGRAM> <arc1 container> [names to replace, e.g. 0100,MAIN or ALL]; stops at the first problem
# With a fifth argument the program itself is replaced too: only after the user agreed, or for your own work
# The installer report is never replaced: one that exists is not from this run, delete it first
set -eu
here=$(cd "$(dirname "$0")" && pwd); scripts=$(dirname "$here"); out=$2
P=$(echo "$3" | tr a-z A-Z)
# same names as installer.py: Z<program>_INS for a program with an SAP name, '/' of a namespace is '#' in file names
case $P in [YZ/]*) own=$P ;; *) own=Z$P ;; esac
INS=${own:0:26}_INS
p=$(echo "$P" | tr 'A-Z/' 'a-z#'); ins=$(echo "$INS" | tr 'A-Z/' 'a-z#')
# Git Bash would turn a namespace name (/FOO/ZBAR) into a Windows path; file paths must still be converted
export MSYS2_ARG_CONV_EXCL="$P;$INS;Throwaway"
python "$1" "$out"; python "$scripts/installer.py" "$out" ${5:+--replace "$5"}
node "$here/arc1_put.mjs" "$4" "$P" "$out/$p.abap" "$P" ${5:+--replace}
node "$here/arc1_put.mjs" "$4" "$INS" "$out/$ins.abap" "Throwaway: installs screens of $P"
node "$here/run_report.mjs" "$INS"
