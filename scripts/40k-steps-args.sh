# Source in Bash. Keep options before the fourteen Lua parameters.
hist=OCS_data_2025_north_194.hist
science=(--seed 133385385 -np 14 -p 4.3299 1 0.122833 0.421507 2.68263
         0.00869636 45.7938 15.7276 -214.591 108.515 182.023 348831 2.33257 2.38195)
offline=(--ignore-checkpoint --checkpoint-interval=120 --snapshot-interval=5)
