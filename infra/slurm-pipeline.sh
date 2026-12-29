#!/bin/sh
# Ein Slurm aus einem einzigen Knoten, für die Tests der FE-Rechnungen in der Pipeline.
# Nur für einen Wegwerf-Rechner: Es installiert Pakete und ersetzt /etc/slurm/slurm.conf.
#   sudo infra/slurm-pipeline.sh
set -eu

apt-get install -y --no-install-recommends munge slurmctld slurmd slurm-client

rechner=$(hostname -s)
cat > /etc/slurm/slurm.conf <<ENDE
ClusterName=pipeline
SlurmctldHost=$rechner(127.0.0.1)
SlurmUser=slurm
AuthType=auth/munge
StateSaveLocation=/var/lib/slurm/slurmctld
SlurmdSpoolDir=/var/lib/slurm/slurmd
SlurmctldPidFile=/run/slurmctld.pid
SlurmdPidFile=/run/slurmd.pid
SlurmctldLogFile=/var/log/slurm/slurmctld.log
SlurmdLogFile=/var/log/slurm/slurmd.log
# Ohne cgroups: Die Grenzen je Auftrag spielen für die Tests keine Rolle
ProctrackType=proctrack/linuxproc
TaskPlugin=task/none
MpiDefault=none
SelectType=select/cons_tres
SelectTypeParameters=CR_CPU
ReturnToService=2
KillWait=2
NodeName=$rechner NodeAddr=127.0.0.1 CPUs=$(nproc) State=UNKNOWN
PartitionName=pipeline Nodes=ALL Default=YES MaxTime=INFINITE State=UP
ENDE
# Slurm 23.11 verlangt trotzdem ein Modul. Das für v1 legt beim Start nichts an
echo "CgroupPlugin=cgroup/v1" > /etc/slurm/cgroup.conf
install -d -o slurm -g slurm /var/lib/slurm/slurmctld /var/lib/slurm/slurmd /var/log/slurm

service munge start
service slurmctld restart
service slurmd restart

# Bereit ist der Cluster erst, wenn der Knoten Aufträge annimmt
for _ in $(seq 30); do
    if [ "$(sinfo -h -o %T 2>/dev/null)" = idle ]; then
        exit 0
    fi
    sleep 1
done
echo "Slurm wurde nicht bereit" >&2
sinfo -R >&2 || true
tail -n 40 /var/log/slurm/*.log >&2
exit 1
