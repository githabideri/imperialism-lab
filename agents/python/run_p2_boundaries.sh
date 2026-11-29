#!/usr/bin/env bash
# P2 boundary lanes: one gateway per lane, ports 8672-8676 only.
#   8672 A  replacement atomicity
#   8673 B  checkpoint v2 exactness
#   8674 C  numeric narrowing
#   8675 E  naval-order validation
#   8676 D  town-rename tool e2e
# Usage: run_p2_boundaries.sh [mode]   (default: all, sequentially)
set -u
cd "$(dirname "$0")"

export IMPERIALISM_GW_BIN=/srv/imperialism-lab/gateway/target/release/imperialism-lab-gateway
export IMPERIALISM_TOWN_RENAME_BIN=/srv/imperialism-lab/tools/town-rename/target/release/town-rename

run() {
  local mode=$1 port=$2
  echo "================ lane $mode (port $port) ================"
  if [ "$mode" = D ]; then
    python3 test_p2_town_rename.py "$port"
  else
    python3 test_p2_boundaries.py "$port" "$mode"
  fi
}

overall=0
case "${1:-all}" in
  A) run A 8672 || overall=1 ;;
  B) run B 8673 || overall=1 ;;
  C) run C 8674 || overall=1 ;;
  E) run E 8675 || overall=1 ;;
  D) run D 8676 || overall=1 ;;
  all)
    run A 8672 || overall=1
    run B 8673 || overall=1
    run C 8674 || overall=1
    run E 8675 || overall=1
    run D 8676 || overall=1
    ;;
  *) echo "usage: $0 [A|B|C|E|D|all]"; exit 2 ;;
esac
exit $overall
