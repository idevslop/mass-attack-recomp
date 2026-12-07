#include <algorithm>
#include <cstdio>
#include <exception>
#include <iostream>
#include <string>

#include "kma/bus.hpp"
#include "kma/layout.hpp"
#include "kma/rom.hpp"

namespace {

std::string hex32(std::uint32_t value) {
    char buffer[16];
    std::snprintf(buffer, sizeof(buffer), "0x%08X", value);
    return buffer;
}

std::string hex(std::uint32_t value) {
    char buffer[16];
    std::snprintf(buffer, sizeof(buffer), "0x%X", value);
    return buffer;
}

void usage() {
    std::cout << "usage: kma <command> <rom>\n"
                 "\n"
                 "ROM inspector for Kirby Mass Attack. The game itself is\n"
                 "built and launched by the desktop launcher\n"
                 "(python tools/launcher.py) or MassAttackLauncher.\n"
                 "\n"
                 "commands:\n"
                 "  info     print header, image sizes and overlay summary\n"
                 "  layout   print the load map and overlap report\n";
}

void print_info(const kma::Rom& rom) {
    const kma::RomHeader& header = rom.header();
    std::uint32_t compressed = 0;
    std::uint32_t init_tables = 0;
    for (const kma::OverlayInfo& overlay : rom.overlays()) {
        compressed += overlay.compressed() ? 1U : 0U;
        init_tables += overlay.has_init_table() ? 1U : 0U;
    }

    std::cout << header.title << " (" << header.game_code << ")\n"
              << "  maker      " << header.maker_code << "\n"
              << "  file       " << rom.size() << " bytes\n"
              << "  ROM size   " << hex(header.rom_size) << "\n"
              << "  ARM9       " << hex(header.arm9_size) << " @ "
              << hex32(header.arm9_ram) << " entry " << hex32(header.arm9_entry)
              << "\n"
              << "  ARM7       " << hex(header.arm7_size) << " @ "
              << hex32(header.arm7_ram) << " entry " << hex32(header.arm7_entry)
              << "\n"
              << "  files      " << rom.fat().size() << "\n"
              << "  overlays   " << rom.overlays().size() << " (" << compressed
              << " compressed, " << init_tables << " init tables)\n";
}

void print_layout(const kma::Rom& rom) {
    const kma::LoadPlan plan = kma::plan_layout(rom);
    std::cout << "load plan\n";
    for (const kma::Placement& placement : plan.placements) {
        std::cout << "  " << placement.name << "  " << hex(placement.size)
                  << " @ " << hex32(placement.base);
        if (placement.entry != 0) {
            std::cout << " entry " << hex32(placement.entry);
        }
        std::cout << "\n";
    }
    std::cout << "  range      " << hex32(plan.lowest) << " .. "
              << hex32(plan.highest) << "\n";

    std::size_t unexpected = 0;
    std::size_t expected = 0;
    for (const kma::Overlap& overlap : plan.overlaps) {
        if (overlap.expected) {
            ++expected;
        } else {
            ++unexpected;
        }
    }

    std::cout << "overlaps     " << unexpected << " unexpected, " << expected
              << " overlay-bank overlaps (expected)\n";
    std::size_t shown = 0;
    for (const kma::Overlap& overlap : plan.overlaps) {
        if (overlap.expected) {
            continue;
        }
        if (shown == 12) {
            break;
        }
        std::cout << "  " << overlap.first << " / " << overlap.second << "  "
                  << hex(overlap.size) << " @ " << hex32(overlap.base) << "\n";
        ++shown;
    }
    if (unexpected > shown) {
        std::cout << "  ... " << (unexpected - shown) << " more\n";
    }

    kma::Bus bus;
    bus.map_default_regions();
    const bool arm9_loaded = bus.load(rom.header().arm9_ram, rom.arm9());
    const bool arm7_loaded = bus.load(rom.header().arm7_ram, rom.arm7());
    std::cout << "memory       " << bus.regions().size() << " regions, "
              << bus.mapped_bytes() << " bytes\n"
              << "images       arm9 " << (arm9_loaded ? "loaded" : "failed")
              << ", arm7 " << (arm7_loaded ? "loaded" : "failed") << "\n";
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 3) {
        usage();
        return 2;
    }

    const std::string command = argv[1];
    const std::string path = argv[2];

    try {
        const kma::Rom rom = kma::Rom::load(path);
        if (command == "info") {
            print_info(rom);
            return 0;
        }
        if (command == "layout") {
            print_layout(rom);
            return 0;
        }
        if (command == "run") {
            std::cerr
                << "kma: the game runtime is launched by MassAttackLauncher "
                   "(tools/launcher.py); this inspector only supports "
                   "info and layout.\n";
            return 2;
        }
        usage();
        return 2;
    } catch (const std::exception& error) {
        std::cerr << "kma: " << error.what() << "\n";
        return 1;
    }
}
