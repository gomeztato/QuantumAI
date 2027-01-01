#!/bin/bash -l
# Launches 4 virtual QPUs on 4 nodes, runs the GHZ with one MPI process per QPU and releases them.
#
# Usage: ./run.sh [-n QUBITS] [-l LEVEL] [-s SHOTS] [-b SIMULATOR]
#   -n  data qubits per QPU (4). The QPUs launched have 4: it fails with more.
#   -l  logging level: debug, info, warning or error (info)
#   -s  shots (1000)
#   -b  CUNQA simulator (Munich)
qubits=4; level=info; shots=1000; simulator=Munich
while getopts "n:l:s:b:h" option; do
    case $option in
        n) qubits=$OPTARG ;;  l) level=$OPTARG ;;
        s) shots=$OPTARG ;;   b) simulator=$OPTARG ;;
        h) sed -n '2,8p' "$0"; exit 0 ;;
        *) sed -n '2,8p' "$0"; exit 2 ;;
    esac
done

here="$(cd "$(dirname "$0")" && pwd)"; cd "$here" || exit 1
[ -d env/install ] || { echo "The environment is missing. Install it with: sbatch --wait install.sbatch"; exit 1; }
source ./activate.sh >/dev/null 2>&1

# Release the QPUs on exit, also after a failure or Ctrl+C
family="ghz_$(date +%s)_$$"; jobfile="logs/$family.job"
trap '[ -s "$jobfile" ] && scancel "$(cat "$jobfile")"' EXIT
trap 'exit 130' INT TERM

bash ./launch_qpus.sh "$family" "$simulator" || exit 1
mkdir -p results

# The processes join the allocation of the QPUs (--overlap), one on each node. When one
# exits, the others have 30 s to do so too: killing them at once would hide the exit code.
srun --jobid="$(cat "$jobfile")" --overlap --kill-on-bad-exit=0 --wait=30 --mpi=pmix -N 4 -n 4 --ntasks-per-node=1 -c 1 --mem=1G \
    python netqmpi_mpi.py --family "$family" --shots "$shots" --log-level "$level" \
    prog_ghz.py --qubits "$qubits" --output "results/ghz_n${qubits}.png"
