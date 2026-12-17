# Host simulation of the F35 hop-order diagnostic

The firmware's core (`Multiprotocol/F35_hopdiag_core.h`) compiled for the PC, driven slot by slot the way the F35
driver calls it, against simulated receivers (`sim.cpp`, models listed at the top).

    g++ -O2 -shared -fPIC -o libhdsim.so sim.cpp
    pip install lupa
    python3 sim_run.py            # 100-check regression: real radio Lua script + real core (out/sim_regression.txt)
    python3 power.py A 4 0.04 20  # steady-state verdict rates (power_results.txt)
    python3 xsm_run.py M 6 0.3 20 # receiver-interrogation verdict rates (out/xsm_power_results.txt)

Simulated logs (`out/*.log`) are checked by the independent analyzer `../hopdiag_host/f35hd_analyze.py`.
