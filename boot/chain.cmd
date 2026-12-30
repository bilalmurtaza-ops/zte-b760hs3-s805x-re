echo "=== STEP 2: Loading Mainline u-boot.ext at 0x01000000 ==="
if fatload usb 0 0x01000000 u-boot.ext; then go 0x01000000; fi;
if fatload usb 1 0x01000000 u-boot.ext; then go 0x01000000; fi;
