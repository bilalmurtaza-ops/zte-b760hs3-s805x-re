echo "Start Amlogic S805X 1GB Mainline U-Boot"
setenv loadaddr "0x02000000"
setenv fdt_addr_r "0x08008000"
setenv kernel_addr_r "0x11000000"
setenv ramdisk_addr_r "0x15000000"

for devtype in usb mmc; do
    for devnum in 0 1 2 3; do
        if test -e ${devtype} ${devnum}:1 uEnv.txt; then
            echo "Loading uEnv.txt from ${devtype} ${devnum}:1..."
            if load ${devtype} ${devnum}:1 ${loadaddr} uEnv.txt; then
                env import -t ${loadaddr} ${filesize}
                setenv bootargs ${APPEND}
                echo "Loading Kernel ${LINUX} to ${kernel_addr_r}..."
                if load ${devtype} ${devnum}:1 ${kernel_addr_r} ${LINUX}; then
                    echo "Loading Initrd ${INITRD} to ${ramdisk_addr_r}..."
                    if load ${devtype} ${devnum}:1 ${ramdisk_addr_r} ${INITRD}; then
                        echo "Loading DTB ${FDT} to ${fdt_addr_r}..."
                        if load ${devtype} ${devnum}:1 ${fdt_addr_r} ${FDT}; then
                            fdt addr ${fdt_addr_r}
                            booti ${kernel_addr_r} ${ramdisk_addr_r} ${fdt_addr_r}
                        fi
                    fi
                fi
            fi
        fi
    done
done
