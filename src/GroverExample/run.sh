#!/bin/bash -l
# Launches 4 virtual QPUs on 4 nodes (a router and 3 workers), runs Grover's algorithm with one
# MPI process per QPU and releases them.
#
# Usage: ./run.sh [-g GATES] [-t TARGET] [-q QUBITS] [-i LAYERS] [-l LEVEL] [-s SHOTS] [-b SIMULATOR]
#   -g  version of the circuit: mcz, cz (only CZ gates and gates of 1 qubit) or cx (only CX) (mcz)
#   -t  bit string to find, of up to 3 times QUBITS bits (101101)
#   -q  data qubits of each worker (2)
#   -i  layers of Grover's algorithm, or 0 for the best number (0)
#   -l  logging level: debug, info, warning or error (info)
#   -s  shots (1000)
#   -b  CUNQA simulator (Aer for mcz, as Munich does not support Z gates with several controls,
#       and Munich for cz and cx, as it is much faster)
gates=mcz; target=101101; qubits=2; layers=0; level=info; shots=1000; simulator=
while getopts "g:t:q:i:l:s:b:h" option; do
    case $option in
        g) gates=$OPTARG ;;
        t) target=$OPTARG ;;  q) qubits=$OPTARG ;;  i) layers=$OPTARG ;;
        l) level=$OPTARG ;;   s) shots=$OPTARG ;;   b) simulator=$OPTARG ;;
        h) sed -n '2,13p' "$0"; exit 0 ;;
        *) sed -n '2,13p' "$0"; exit 2 ;;
    esac
done
[ -n "$simulator" ] || { [ "$gates" = mcz ] && simulator=Aer || simulator=Munich; }

here="$(cd "$(dirname "$0")" && pwd)"; cd "$here" || exit 1
base="$here/../GHZExample"
[ -d "$base/env/install" ] && [ -d netqmpi ] || { echo "Install GHZExample first, and then run ./install.sh"; exit 1; }
source "$base/activate.sh" >/dev/null 2>&1
export PYTHONPATH="$here/netqmpi:$here:$PYTHONPATH"     # netQMPI with the added operations, and this example

# Release the QPUs on exit, also after a failure or Ctrl+C
family="grover_$(date +%s)_$$"; jobfile="$base/logs/$family.job"
trap '[ -s "$jobfile" ] && scancel "$(cat "$jobfile")"' EXIT
trap 'exit 130' INT TERM

# As in the paper, the router has one data qubit for each worker in use. Each QPU also has one
# communication qubit. Their size matters: the simulator handles all the qubits together.
[[ "$target" =~ ^[01]+$ && "$qubits" =~ ^[1-9][0-9]*$ ]] || { echo "TARGET must be a bit string, and QUBITS 1 or more"; exit 2; }
workers=$(( (${#target} + qubits - 1) / qubits )); [ "$workers" -le 3 ] || { echo "$target does not fit in 3 workers of $qubits qubits"; exit 2; }
files="$here/results/qpus"; mkdir -p "$files"
qpu() { printf '{"name": "%s", "description": "Created by run.sh", "num_qubits": [%d, 1]}\n' "$1" "$2" > "$files/$family-$1.json"; }
qpu router "$workers"; qpu worker "$qubits"
worker="\"$files/$family-worker.json\""
echo "{\"backends\": [\"$files/$family-router.json\", $worker, $worker, $worker]}" > "$files/$family.json"

bash "$base/launch_qpus.sh" "$family" "$simulator" "$files/$family.json" || exit 1

# The processes join the allocation of the QPUs (--overlap), one on each node. When one
# exits, the others have 30 s to do so too: killing them at once would hide the exit code.
srun --jobid="$(cat "$jobfile")" --overlap --kill-on-bad-exit=0 --wait=30 --mpi=pmix -N 4 -n 4 --ntasks-per-node=1 -c 1 --mem=1G \
    python "$base/netqmpi_mpi.py" --family "$family" --shots "$shots" --log-level "$level" \
    prog_grover.py --gates "$gates" --target "$target" --qubits "$qubits" --layers "$layers" \
    --output "results/grover_${target}_${gates}.png"
