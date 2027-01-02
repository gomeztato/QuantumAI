#!/bin/bash -l
# Launches 4 virtual QPUs on 4 nodes, runs the distributed inverse Fourier transform with one MPI
# process per QPU, with several tolerances, and releases them.
#
# Usage: ./run.sh [-e TOLERANCES] [-q QUBITS] [-n NODES] [-x VALUE] [-i INPUT] [-p PRUNING] [-l LEVEL] [-s SHOTS] [-b SIMULATOR]
#   -e  tolerances from 0 to 1, separated by commas. With 0, the transform is exact (0,0.02,0.1)
#   -q  qubits of the transform on each QPU (4)
#   -n  QPUs used, from 1 to 4 (4)
#   -x  number encoded in the input (the largest one, which is the most affected by pruning)
#   -i  input: fourier, the Fourier transform of the number, or basis, the number itself (fourier)
#   -p  rotations removed: block, qubit or gate (block)
#   -l  logging level: debug, info, warning or error (info)
#   -s  shots (1000)
#   -b  CUNQA simulator (Munich)
qubits=4; level=info; shots=1000; simulator=Munich; options=()
while getopts "e:q:n:x:i:p:l:s:b:h" option; do
    case $option in
        e) options+=(--epsilon "$OPTARG") ;;  q) qubits=$OPTARG ;;
        n) options+=(--nodes "$OPTARG") ;;    x) options+=(--value "$OPTARG") ;;
        i) options+=(--input "$OPTARG") ;;    p) options+=(--pruning "$OPTARG") ;;
        l) level=$OPTARG ;;  s) shots=$OPTARG ;;  b) simulator=$OPTARG ;;
        h) sed -n '2,15p' "$0"; exit 0 ;;
        *) sed -n '2,15p' "$0"; exit 2 ;;
    esac
done
[[ "$qubits" =~ ^[1-9][0-9]*$ ]] || { echo "QUBITS must be 1 or more"; exit 2; }

here="$(cd "$(dirname "$0")" && pwd)"; cd "$here" || exit 1
base="$here/../GHZExample"
[ -d "$base/env/install" ] || { echo "Install GHZExample first: cd ../GHZExample && sbatch --wait install.sbatch"; exit 1; }
source "$base/activate.sh" >/dev/null 2>&1
export PYTHONPATH="$here:$PYTHONPATH"

# Release the QPUs on exit, also after a failure or Ctrl+C
family="iqft_$(date +%s)_$$"; jobfile="$base/logs/$family.job"
trap '[ -s "$jobfile" ] && scancel "$(cat "$jobfile")"' EXIT
trap 'exit 130' INT TERM

# Each QPU has the qubits of the transform and one communication qubit. Their size matters: the
# simulator handles all the qubits together
mkdir -p results/qpus; backend="$here/results/qpus/$family.json"
printf '{"name": "node", "description": "Created by run.sh", "num_qubits": [%d, 1]}\n' "$qubits" > "$backend"
bash "$base/launch_qpus.sh" "$family" "$simulator" "$backend" || exit 1

# The processes join the allocation of the QPUs (--overlap), one on each node. When one
# exits, the others have 30 s to do so too: killing them at once would hide the exit code.
srun --jobid="$(cat "$jobfile")" --overlap --kill-on-bad-exit=0 --wait=30 --mpi=pmix -N 4 -n 4 --ntasks-per-node=1 -c 1 --mem=1G \
    python "$base/netqmpi_mpi.py" --family "$family" --shots "$shots" --log-level "$level" \
    prog_iqft.py --qubits "$qubits" "${options[@]}" --output "results/$family.png"
