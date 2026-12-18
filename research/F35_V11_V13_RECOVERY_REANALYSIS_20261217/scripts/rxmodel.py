"""Receiver recovery model: after its last received packet at t=0 the receiver stays on the old channel until T0, then
listens on cycle step 1 during [T0, T0+D), step 2 during [T0+D, T0+2D), ..., cycling through its 4-channel cycle
(step 4 = the old channel again). It catches the first packet sent on the channel it is listening on."""
S = 3.97

def channel_at(t, T0, D):
    if t < T0:
        return 0
    return (1 + int((t - T0) // D)) % 4

def catches(t_ms_list, step_of_slot, T0, D):
    """t_ms_list: times (since last reception) of packets; step_of_slot: cycle step of the channel each packet is on."""
    return [k for k, (t, s) in enumerate(zip(t_ms_list, step_of_slot)) if channel_at(t, T0, D) == s]
