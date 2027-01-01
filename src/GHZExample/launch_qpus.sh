#!/bin/bash -l
# Launches 4 virtual QPUs, each on its own node, and waits until they are ready.
# Usage: ./launch_qpus.sh [FAMILY] [SIMULATOR] [QPU_FILE]     Release them with: scancel JOB_ID
# QPU_FILE sets the qubits of each QPU (by default vqpu_4q.json, with 4). It must be an absolute path.
here="$(cd "$(dirname "$0")" && pwd)"; cd "$here" && mkdir -p logs || exit 1
source "$here/activate.sh" >/dev/null 2>&1
family="${1:-ghz4}"; simulator="${2:-Munich}"; backend="${3:-$here/vqpu_4q.json}"
reg="$STORE/.cunqa/qpus/$family"        # CUNQA registers each running QPU here
if compgen -G "$reg/*.json" >/dev/null; then echo "There are already QPUs in family $family"; exit 1; fi

job=$(sbatch --parsable vqpus.sbatch "$family" "$simulator" "$backend") || exit 1
echo "$job" > "logs/$family.job"
echo "Job $job submitted (nodes that are powered down take a few minutes to start)"
for _ in $(seq 1 360); do
    ready=$(compgen -G "$reg/${job}_*.json" | wc -l)
    [ "$ready" -eq 4 ] && break
    [ -z "$(squeue -h -j "$job" 2>/dev/null)" ] && { echo "The job ended too early:"; tail -20 "logs/vqpus-$job.log"; exit 1; }
    sleep 2
done
[ "$ready" -eq 4 ] || { echo "Timed out: $ready of 4 QPUs ready"; scancel "$job"; exit 1; }

# Check that no two QPUs share a node
python - "$reg" <<'P' || { scancel "$job"; exit 1; }
import glob, json, sys
def find(obj, key):
    if isinstance(obj, dict):
        if key in obj: return obj[key]
        for v in obj.values():
            r = find(v, key)
            if r is not None: return r
nodes = []
for i, f in enumerate(sorted(glob.glob(sys.argv[1] + "/*.json"))):
    d = json.load(open(f)); nodes.append(find(d, "nodename"))
    print(f"  QPU {i}: node {nodes[-1]}, qubits [data, communication] = {find(d, 'num_qubits')}")
ok = len(nodes) == 4 and None not in nodes and len(set(nodes)) == 4
print("Each QPU on a different node:", "YES" if ok else "NO")
sys.exit(not ok)
P
