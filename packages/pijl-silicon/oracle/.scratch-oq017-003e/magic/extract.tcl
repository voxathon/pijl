puts "OQ017_TECH [tech name]"
gds read {/opt/pdks/ciel/gf180mcu/versions/354ca965b3ea7bc881dc849e27f00d1e1d7a2376/gf180mcuA/libs.ref/gf180mcu_fd_sc_mcu7t5v0/gds/gf180mcu_fd_sc_mcu7t5v0.gds}
load {gf180mcu_fd_sc_mcu7t5v0__clkinv_1}
puts "OQ017_CELL [cellname list self]"
extract all
ext2spice lvs
ext2spice -o {extracted_lvs.spice}
ext2spice
ext2spice -o {extracted_full.spice}
quit -noprompt
