// The in-process core (host/libgbahost.so over libmgba) on a tiny hand-assembled ROM, so
// no game is needed. Without libgbahost.so (`make host`) these pass trivially.
using System;
using System.IO;
using Emerald.Bridge;
using Xunit;

namespace Emerald.Bridge.Tests;

public class CoreTests
{
    // Assembled with arm-none-eabi-as from (ARM code at 0xC0, after the header):
    //
    //   start: ldr r0, =0x03007FFC        ; BIOS: user IRQ handler = irq
    //          adr r1, irq
    //          str r1, [r0]
    //          ldr r0, =0x04000004        ; DISPSTAT: VBlank IRQ on
    //          mov r1, #8
    //          strh r1, [r0]
    //          ldr r0, =0x04000200        ; IE = VBlank, IME = 1
    //          mov r1, #1
    //          strh r1, [r0]
    //          str r1, [r0, #8]
    //          mov r4, #0x02000000        ; [r4] loops done, [r4+4] busy, [r4+8] intrCheck
    //          mov r5, #0
    //   loop:  ldrh r1, [r4, #8]          ; WaitForVBlank, as Emerald does it:
    //          bic r1, r1, #1             ;   intrCheck &= ~INTR_FLAG_VBLANK
    //          strh r1, [r4, #8]
    //   wait:  ldrh r1, [r4, #8]          ;   while (!(intrCheck & INTR_FLAG_VBLANK));
    //          tst r1, #1
    //          beq wait
    //          add r5, r5, #1
    //          str r5, [r4]
    //          tst r5, #7
    //          bne loop
    //          mov r1, #1                 ; every 8th loop: work for about two frames
    //          str r1, [r4, #4]
    //          ldr r2, =40000
    //   busy:  subs r2, r2, #1
    //          bne busy
    //          mov r1, #0
    //          str r1, [r4, #4]
    //          b loop
    //   irq:   mov r0, #0x04000000        ; acknowledge IF, and intrCheck |= IF
    //          add r0, r0, #0x200
    //          ldrh r1, [r0, #2]
    //          strh r1, [r0, #2]
    //          mov r0, #0x02000000
    //          ldrh r2, [r0, #8]
    //          orr r2, r2, r1
    //          strh r2, [r0, #8]
    //          bx lr
    //          .pool
    static readonly uint[] LagLoop =
    {
        0xE59F0094, 0xE28F106C, 0xE5801000, 0xE59F008C, 0xE3A01008, 0xE1C010B0, 0xE59F0084, 0xE3A01001,
        0xE1C010B0, 0xE5801008, 0xE3A04402, 0xE3A05000, 0xE1D410B8, 0xE3C11001, 0xE1C410B8, 0xE1D410B8,
        0xE3110001, 0x0AFFFFFC, 0xE2855001, 0xE5845000, 0xE3150007, 0x1AFFFFF5, 0xE3A01001, 0xE5841004,
        0xE59F2040, 0xE2522001, 0x1AFFFFFD, 0xE3A01000, 0xE5841004, 0xEAFFFFED, 0xE3A00301, 0xE2800C02,
        0xE1D010B2, 0xE1C010B2, 0xE3A00402, 0xE1D020B8, 0xE1822001, 0xE1C020B8, 0xE12FFF1E, 0x03007FFC,
        0x04000004, 0x04000200, 0x00009C40,
    };

    static GbaCore? Open(uint[] code)
    {
        var rom = new byte[0xC0 + code.Length * 4];
        BitConverter.GetBytes(0xEA00002Eu).CopyTo(rom, 0);   // b 0xC0
        rom[0xB2] = 0x96;                                    // fixed header byte
        for (int i = 0; i < code.Length; i++) BitConverter.GetBytes(code[i]).CopyTo(rom, 0xC0 + i * 4);
        var path = Path.Combine(Path.GetTempPath(), $"gba3d-test-{Guid.NewGuid():N}.gba");
        File.WriteAllBytes(path, rom);
        try
        {
            return new GbaCore(path);
        }
        catch (Exception e) when (e is CoreException { Message: var m } && m.StartsWith("libgbahost.so not found")
                                  || e is DllNotFoundException)
        {
            return null;
        }
        finally
        {
            File.Delete(path);
        }
    }

    /// <summary>EmeraldHost reads the game only between its frames, and tells them apart by
    /// the VBlank bit of gMain.intrCheck: WaitForVBlank clears it and the VBlank interrupt
    /// sets it. That works because a frame ends as VBlank starts, before the interrupt is
    /// handled: the bit is clear if the game was waiting for the frame to end, and still set
    /// from the frame before if it was busy.</summary>
    [Fact]
    public void FrameEndsBeforeTheVBlankInterruptIsHandled()
    {
        using var core = Open(LagLoop);
        if (core == null) return;
        int busy = 0, waiting = 0;
        for (int i = 0; i < 240; i++)
        {
            core.RunFrame();
            bool working = core.U32(0x02000004) != 0;
            bool vblankSeen = (core.U16(0x02000008) & 1) != 0;
            Assert.Equal(working, vblankSeen);
            if (working) busy++; else waiting++;
        }
        Assert.InRange(busy, 30, 90);         // about two busy frames in every nine
        Assert.InRange(waiting, 150, 210);
    }

    /// <summary>The I/O registers read as the game last wrote them, write-only ones too:
    /// the battle transitions are read from scroll, window and DMA registers.</summary>
    [Fact]
    public void WriteOnlyIoRegistersReadAsWritten()
    {
        //   ldr r0, =0x04000000
        //   ldr r1, =0x123
        //   strh r1, [r0, #0x14]   ; BG1HOFS
        //   strh r1, [r0, #0x40]   ; WIN0H
        //   b .
        using var core = Open(new uint[] { 0xE59F000C, 0xE59F100C, 0xE1C011B4, 0xE1C014B0, 0xEAFFFFFE, 0x04000000, 0x00000123 });
        if (core == null) return;
        core.RunFrame();
        Assert.Equal(0x123, core.U16(0x04000014));
        Assert.Equal(0x123, core.U16(0x04000040));
    }
}
