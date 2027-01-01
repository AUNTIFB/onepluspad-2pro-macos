// SPDX-License-Identifier: BSD-2-Clause-Patent
// The displays of sm8750-dp=2, for an open link: over AUX they say what a monitor with sound does that always locks. Uhd has 3840x2160
// and 2560x1440 at 60 Hz in CVT reduced blanking, Qhd the second alone; Uhd120 takes four lanes and has, beside Uhd's, 3840x2160 at
// 120 Hz (CTA's VIC 118), which only DSC brings within the link.
#pragma once
#include "DpHw.h"

namespace sm8750dp {

enum class DpTestDisplay : uint8_t { None, Uhd, Qhd, Uhd120 };

constexpr uint8_t dpTestLanes(DpTestDisplay display) { return display == DpTestDisplay::Uhd120 ? 4 : 2; }

constexpr uint8_t dpTestEdid(DpTestDisplay display, size_t at)
{
  constexpr uint8_t base[] = {
    0x00, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0x00, 0x52, 0x74, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x01, 0x04, 0xa5, 0x00, 0x00, 0x00, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x4d, 0xd0, 0x00, 0xa0, 0xf0, 0x70, 0x3e, 0x80, 0x30, 0x20,
    0x35, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x1a, 0x56, 0x5e, 0x00, 0xa0, 0xa0, 0xa0, 0x29, 0x50,
    0x30, 0x20, 0x35, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x1a, 0x00, 0x00, 0x00, 0xfc, 0x00, 0x44,
    0x69, 0x73, 0x70, 0x6c, 0x61, 0x79, 0x50, 0x6f, 0x72, 0x74, 0x0a, 0x20, 0x00, 0x00, 0x00, 0x10,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01,
  };
  constexpr uint8_t cta[] = {2, 3, 4, 0x40}, cta120[] = {2, 3, 6, 0x40, 0x41, 118};   // no descriptors, basic audio; a video block
  constexpr size_t kBlock = 128, kProduct = 10, kFirst = 54, kNext = 18, kEmpty = 108;   // EDID 1.4, section 3
  if (at % kBlock == kBlock - 1) {
    unsigned sum = 0;
    for (size_t i = at - at % kBlock; i < at; ++i) sum += dpTestEdid(display, i);
    return uint8_t(0u - sum);
  }
  if (at >= kBlock) {
    const size_t i = at - kBlock;
    return display == DpTestDisplay::Uhd120 ? (i < sizeof cta120 ? cta120[i] : 0) : i < sizeof cta ? cta[i] : 0;
  }
  if (at == kProduct) return uint8_t(uint8_t(display) - 1);
  if (display == DpTestDisplay::Qhd) {
    if (at >= kFirst && at < kFirst + kNext) return base[at + kNext];
    if (at >= kFirst + kNext && at < kFirst + 2 * kNext) return base[at - kFirst - kNext + kEmpty];
  }
  return base[at];
}

constexpr uint8_t dpTestDpcd(DpTestDisplay display, uint32_t address)
{
  const bool dsc = display == DpTestDisplay::Uhd120;
  switch (address) {
    case 0x000: return 0x14;   // DisplayPort 1.4
    case 0x001: return 0x1e;   // HBR3
    case 0x002: return 0x80 | dpTestLanes(display);
    case 0x003: case 0x006: return 1;
    case 0x202: return 0x77;   // the lanes equalized
    case 0x203: return dpTestLanes(display) == 4 ? 0x77 : 0;
    case 0x204: return 1;      // and aligned
    // DSC 1.2, two or four slices of a line, 2560 wide and 340 MHz each, block prediction, RGB of 8 bits; FEC, and that it corrects.
    case 0x060: case 0x066: case 0x069: case 0x06b: case 0x090: case 0x280: return dsc;
    case 0x061: return dsc ? 0x21 : 0;
    case 0x064: return dsc ? 0x0a : 0;
    case 0x06a: return dsc ? 2 : 0;
    case 0x06c: return dsc ? 8 : 0;
    default: return 0;
  }
}

}  // namespace sm8750dp
