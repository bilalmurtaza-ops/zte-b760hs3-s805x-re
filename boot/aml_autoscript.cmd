echo "=== STEP 1: Launching Safe Chain Loader at 0x02000000 ==="
if fatload usb 0 0x02000000 chain.scr; then autoscr 0x02000000; fi;
if fatload usb 1 0x02000000 chain.scr; then autoscr 0x02000000; fi;
