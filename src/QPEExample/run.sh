#!/bin/bash -l
# Launches 4 virtual QPUs on 4 nodes, runs an iterative phase estimation whose state travels through
# them, with one MPI process per QPU, and releases them.
#
# Usage: ./run.sh [-m BITS] [-q QUBITS] [-k EIGENVECTOR] [-l LEVEL] [-s SHOTS] [-b SIMULATOR]
#   -m  bits of the phase, each one measured in the next QPU (4)
#   -q  qubits of the register. The operator has 2^QUBITS eigenvectors (4)
#   -k  eigenvector of the first case, from 0 to 2^QUBITS - 1 (11)
#   -l  logging level: debug, info, warning or error (info)
#   -s  shots (1000)
#   -b  CUNQA simulator (Munich)
qubits=4; level=info; shots=1000; simulator=Munich; options=()
while getopts "m:q:k:l:s:b:h" option; do
    case $option in
        m) options+=(--bits "$OPTARG") ;;  q) qubits=$OPTARG ;;
        k) options+=(--eigenvector "$OPTARG") ;;
        l) level=$OPTARG ;;  s) shots=$OPTARG ;;  b) simulator=$OPTARG ;;
        h) sed -n '2,11p' "$0"; exit 0 ;;
        *) sed -n '2,11p' "$0"; exit 2 ;;
    esac
done
[[ "$qubits" =~ ^[1-9][0-9]*$ ]] || { echo "QUBITS must be 1 or more"; exit 2; }

here="$(cd "$(dirname "$0")" && pwd)"; cd "$here" || exit 1
base="$here/../GHZExample"
[ -d "$base/env/install" ] && [ -d netqmpi ] || { echo "Install GHZExample first, and then run ./install.sh"; exit 1; }
source "$base/activate.sh" >/dev/null 2>&1
export PYTHONPATH="$here/netqmpi:$here:$PYTHONPATH"     # netQMPI with the added operations, and this example

# Release the QPUs on exit, also after a failure or Ctrl+C
family="qpe_$(date +%s)_$$"; jobfile="$base/logs/$family.job"
trap '[ -s "$jobfile" ] && scancel "$(cat "$jobfile")"' EXIT
trap 'exit 130' INT TERM

# Each QPU has the register, an auxiliary qubit and one communication qubit. Their size matters:
# the simulator handles all the qubits together
mkdir -p results/qpus; backend="$here/results/qpus/$family.json"
printf '{"name": "node", "description": "Created by run.sh", "num_qubits": [%d, 1]}\n' "$((qubits + 1))" > "$backend"
bash "$base/launch_qpus.sh" "$family" "$simulator" "$backend" || exit 1

# The processes join the allocation of the QPUs (--overlap), one on each node. When one
# exits, the others have 30 s to do so too: killing them at once would hide the exit code.
srun --jobid="$(cat "$jobfile")" --overlap --kill-on-bad-exit=0 --wait=30 --mpi=pmix -N 4 -n 4 --ntasks-per-node=1 -c 1 --mem=1G \
    python "$base/netqmpi_mpi.py" --family "$family" --shots "$shots" --log-level "$level" \
    prog_qpe.py --qubits "$qubits" "${options[@]}" --output "results/$family.png"
