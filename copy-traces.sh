#!/usr/bin/env bash

traces=(
  # Type A
  # msr_src1_1
  msr_web_2
  # msr_proj_2
  # cluster34

  # Type B
  # msr_usr_1
  # cluster45
  # 202401_kv_traces_all_sort
  # wiki_2019t
)

for trace in "${traces[@]}"; do
    scp -r "$VM_TARGET":~/cache-metrics/traces/"$trace" traces/
done
