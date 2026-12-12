# -*- coding: utf-8 -*-
r"""GAME.EXE 한글 빌드 (2026-12-13) — 디스크 쓰기 없음, work/build/GAME.EXE 만 만든다.

새 구역 .kr (VA 0x17A000, 읽기·쓰기·실행) = [자료: 글꼴 벌 표·은행 텍스처 이름·은행 0x402 B 표] + [훅 코드]
원래 코드 고침(전부 «mov.l 리터럴,r0 / jmp @r0» 또는 리터럴 바꾸기):
  0x739E2 malloc 크기 리터럴 0x73AF0: 0x44C → 0x4A0 (글꼴 구조체 뒤 +0x44C 바탕 글꼴·+0x450 은행 16칸·+0x490 은행 수)
  0x73ABC fclose 리터럴 0x73B24 → hookL (원래 fclose 를 부른 뒤 «이 글꼴 이름의 한글 은행»을 적재)
  0x73C58 글꼴 해제 → hookF (은행까지 해제)
  0x73D6C 출력 함수 자동 줄바꿈 미리 재기 → hookW · 0x74032 정렬 폭 재기 → hookA · 0x740E8 그리기 글자 읽기 → hookD
  0x74934 문자열 폭 → kwidth
한글 부호 = [0x80+은행][0x80+칸] (tools/krfont.py). 그리기에서 은행이 바뀌면 글꼴 포인터(@(12,r14))·재질(@68)을
바꾸고 0xD7408(재질)로 갈아 끼운 뒤 텍스처 역수(@88/@76)를 다시 계산한다.
검사: 모든 명령 capstone 되읽기 대조 · 덮어쓴 자리로 들어오는 분기·PC 상대 리터럴 읽기 0 · 고친 리터럴의 다른 사용처 0
  python tools/build_exe.py"""
import os, sys, struct, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import sh4asm as A
SRC = os.path.join(ROOT, 'work', 'disc', 'GAME.EXE')
OUT = os.path.join(ROOT, 'work', 'build', 'GAME.EXE')
KR_VA = 0x17A000
SETS = ['dci_btnfont', 'space2', 'space3', 'smlfont']


class PE:
    def __init__(self, b):
        self.b = bytearray(b)
        pe = struct.unpack_from('<I', b, 0x3c)[0]; self.pe = pe; self.opt = pe + 24
        self.ib = struct.unpack_from('<I', b, self.opt + 28)[0]
        self.nsec = struct.unpack_from('<H', b, pe + 6)[0]
        self.sh = self.opt + struct.unpack_from('<H', b, pe + 20)[0]
    def secs(self):
        return [struct.unpack_from('<8sIIII', self.b, self.sh + 40 * i) for i in range(self.nsec)]
    def off(self, va):
        for n, vs, ra, rs, ro in self.secs():
            if self.ib + ra <= va < self.ib + ra + rs: return va - self.ib - ra + ro
        raise ValueError(hex(va))
    def add_section(self, name, va, data, flags=0xE0000020):
        assert self.sh + 40 * (self.nsec + 1) <= struct.unpack_from('<I', self.b, self.opt + 60)[0], '섹션 머리 자리 없음'
        last = self.secs()[-1]; assert va - self.ib >= last[2] + last[1]
        raw = (len(self.b) + 0x1FF) & ~0x1FF
        rs = (len(data) + 0x1FF) & ~0x1FF
        self.b += bytes(raw - len(self.b)) + data + bytes(rs - len(data))
        struct.pack_into('<8sIIIIIIHHI', self.b, self.sh + 40 * self.nsec, name, len(data), va - self.ib, rs, raw, 0, 0, 0, 0, flags)
        self.nsec += 1; struct.pack_into('<H', self.b, self.pe + 6, self.nsec)
        struct.pack_into('<I', self.b, self.opt + 56, (va - self.ib + len(data) + 0xFFF) & ~0xFFF)


def jump_stub(at, target):
    """at 에 «mov.l @(1,pc),r0 / jmp @r0 / nop (/ nop) / .long target» — 리터럴 정렬에 맞춘 길이 반환"""
    if at % 4 == 0: return bytes.fromhex('01d02b40 0900 0900'.replace(' ', '')) + struct.pack('<I', target)
    return bytes.fromhex('01d02b40 0900'.replace(' ', '')) + struct.pack('<I', target)


CODE = r'''
; ===== hookD: 그리기 루프 글자 읽기 (0x740E8 에서 jmp) — r14·r15 = 출력 함수 틀 =====
hookD:
  mov.l @(28,r15),r1
  mov.l @(40,r15),r3
  add r3,r1
  mov.b @r1,r2
  extu.b r2,r2
  mov.l @(12,r14),r4
  mov.l #0x44c,r0
  mov.l @(r0,r4),r5
  tst r5,r5
  bf d_hb
  mov r4,r5
d_hb:
  mov r2,r0
  add #-128,r0
  mov #16,r6
  cmp/hs r6,r0
  bt d_lat
  mov.b @(1,r1),r0
  extu.b r0,r7
  mov r7,r0
  add #-128,r0
  mov #96,r6
  cmp/hs r6,r0
  bt d_lat
  mov r2,r0
  add #-128,r0
  shll2 r0
  mov.l #0x450,r6
  add r6,r0
  mov.l @(r0,r5),r6
  add #1,r3
  mov.l r3,@(40,r15)
  tst r6,r6
  bt d_skip
  mov.l r7,@(36,r15)
  cmp/eq r6,r4
  bt d_kgo
  mov r6,r4
  bsr swfont
  nop
d_kgo:
  mov.l #0x74128,r0
  jmp @r0
  nop
d_skip:
  mov.l #0x740d4,r0
  jmp @r0
  nop
d_lat:
  mov.l r2,@(36,r15)
  cmp/eq r5,r4
  bt d_lgo
  mov r5,r4
  bsr swfont
  nop
d_lgo:
  mov.l @(36,r15),r2
  mov #10,r1
  cmp/eq r1,r2
  bt d_nl
  mov.l #0x7410c,r0
  jmp @r0
  nop
d_nl:
  mov.l #0x744e6,r0
  jmp @r0
  nop
.pool
; ----- swfont(r4 = 새 글꼴): 글꼴·재질 갈아 끼우기 (bsr 로 불림 → 틀 오프셋 +4) -----
swfont:
  sts.l pr,@-r15
  mov.l @(12,r14),r1
  mov #72,r0
  mov.l @(r0,r15),r2
  sub r1,r2
  add r4,r2
  mov.l r2,@(r0,r15)
  mov.l r4,@(12,r14)
  mov r2,r4
  mov #0,r5
  mov.l #0xd7408,r0
  jsr @r0
  nop
  mov #72,r0
  mov.l @(r0,r15),r1
  mov.l @(8,r1),r1
  mov #40,r0
  mov.w @(r0,r1),r2
  extu.w r2,r2
  fldi1 fr1
  lds r2,fpul
  float fpul,fr2
  fdiv fr2,fr1
  mov #92,r0
  fmov.s fr1,@(r0,r15)
  mov #42,r0
  mov.w @(r0,r1),r2
  extu.w r2,r2
  fldi1 fr3
  lds r2,fpul
  float fpul,fr2
  fdiv fr2,fr3
  mov #80,r0
  fmov.s fr3,@(r0,r15)
  lds.l @r15+,pr
  rts
  nop
.pool
; ===== hookA: 줄 정렬 폭 재기 (0x74032 에서 jmp) =====
hookA:
  mov.l @(28,r15),r1
  mov.l @(48,r15),r3
  add r3,r1
  mov.b @r1,r2
  extu.b r2,r2
  mov.l r2,@(36,r15)
  mov #10,r0
  cmp/eq r0,r2
  bt a_nl
  mov r2,r0
  add #-128,r0
  mov #16,r6
  cmp/hs r6,r0
  bt a_lat
  mov.b @(1,r1),r0
  extu.b r0,r7
  mov r7,r0
  add #-128,r0
  mov #96,r6
  cmp/hs r6,r0
  bt a_lat
  mov.l @(12,r14),r4
  mov.l #0x44c,r0
  mov.l @(r0,r4),r5
  tst r5,r5
  bf a_hb
  mov r4,r5
a_hb:
  mov r2,r0
  add #-128,r0
  shll2 r0
  mov.l #0x450,r6
  add r6,r0
  mov.l @(r0,r5),r6
  mov #0,r1
  tst r6,r6
  bt a_add
  mov.l #0x102,r0
  add r7,r0
  mov.b @(r0,r6),r1
  extu.b r1,r1
a_add:
  mov.l @(52,r15),r2
  add r1,r2
  mov.l r2,@(52,r15)
  add #1,r3
  mov.l r3,@(48,r15)
  mov.l #0x74022,r0
  jmp @r0
  nop
a_lat:
  mov.l #0x7405c,r0
  jmp @r0
  nop
a_nl:
  mov.l #0x74090,r0
  jmp @r0
  nop
.pool
; ===== hookW: 자동 줄바꿈 미리 재기·복사 (0x73D6C 에서 jmp), 줄 버퍼 = r15+0x94 =====
hookW:
  mov.l @(28,r15),r1
  mov.l @(40,r15),r3
  add r3,r1
  mov.b @r1,r2
  extu.b r2,r2
  mov.l r2,@(36,r15)
  mov #10,r0
  cmp/eq r0,r2
  bf w_1
  mov #-1,r1
  mov #64,r0
  mov.l r1,@(r0,r15)
  mov #0,r1
  mov.l r1,@(52,r15)
  mov.l #0x73dfa,r0
  jmp @r0
  nop
w_1:
  mov r2,r0
  add #-128,r0
  mov #16,r6
  cmp/hs r6,r0
  bt w_lat
  mov.b @(1,r1),r0
  extu.b r0,r7
  mov r7,r0
  add #-128,r0
  mov #96,r6
  cmp/hs r6,r0
  bt w_lat
  mov.l @(12,r14),r4
  mov.l #0x44c,r0
  mov.l @(r0,r4),r5
  tst r5,r5
  bf w_hb
  mov r4,r5
w_hb:
  mov r2,r0
  add #-128,r0
  shll2 r0
  mov.l #0x450,r6
  add r6,r0
  mov.l @(r0,r5),r6
  mov #0,r1
  tst r6,r6
  bt w_chk
  mov.l #0x102,r0
  add r7,r0
  mov.b @(r0,r6),r1
  extu.b r1,r1
w_chk:
  mov.l @(52,r15),r2
  add r1,r2
  mov.l @(16,r14),r4
  mov.w @(2,r4),r0
  extu.w r0,r4
  cmp/gt r4,r2
  bf w_copy
  mov #64,r0
  mov.l @(r0,r15),r2
  cmp/pz r2
  bf w_nosp
  mov r15,r4
  add #127,r4
  add #21,r4
  add r2,r4
  mov #10,r0
  mov.b r0,@r4
  bra w_brk
  nop
w_nosp:
  mov r15,r4
  add #127,r4
  add #21,r4
  mov.l @(48,r15),r2
  add r2,r4
  mov #10,r0
  mov.b r0,@r4
  add #1,r2
  mov.l r2,@(48,r15)
w_brk:
  mov #-1,r2
  mov #64,r0
  mov.l r2,@(r0,r15)
  mov #0,r2
  mov.l r2,@(52,r15)
w_copy:
  mov r15,r4
  add #127,r4
  add #21,r4
  mov.l @(48,r15),r2
  add r2,r4
  mov.l @(36,r15),r0
  mov.b r0,@r4
  mov r7,r0
  mov.b r0,@(1,r4)
  add #2,r2
  mov.l r2,@(48,r15)
  mov.l @(52,r15),r2
  add r1,r2
  mov.l r2,@(52,r15)
  mov.l @(40,r15),r3
  add #1,r3
  mov.l r3,@(40,r15)
  mov.l #0x73d5c,r0
  jmp @r0
  nop
w_lat:
  mov.l #0x73d8c,r0
  jmp @r0
  nop
.pool
; ===== kwidth(r4 문자열, r5 글꼴) → r0 첫 줄 폭 (0x74934 대신) =====
kwidth:
  mov.l #0x44c,r0
  mov.l @(r0,r5),r1
  tst r1,r1
  bf k_hb
  mov r5,r1
k_hb:
  mov #0,r3
k_lp:
  mov.b @r4+,r2
  extu.b r2,r2
  tst r2,r2
  bt k_end
  mov #10,r0
  cmp/eq r0,r2
  bt k_end
  mov r2,r0
  add #-128,r0
  mov #16,r6
  cmp/hs r6,r0
  bt k_lat
  mov.b @r4,r7
  extu.b r7,r7
  mov r7,r0
  add #-128,r0
  mov #96,r6
  cmp/hs r6,r0
  bt k_lat
  add #1,r4
  mov r2,r0
  add #-128,r0
  shll2 r0
  mov.l #0x450,r6
  add r6,r0
  mov.l @(r0,r1),r6
  tst r6,r6
  bt k_lp
  mov.l #0x102,r0
  add r7,r0
  mov.b @(r0,r6),r2
  extu.b r2,r2
  add r2,r3
  bra k_lp
  nop
k_lat:
  mov.l #0x102,r0
  add r2,r0
  mov.b @(r0,r1),r2
  extu.b r2,r2
  add r2,r3
  bra k_lp
  nop
k_end:
  mov r3,r0
  rts
  nop
.pool
; ===== hookL: 글꼴 적재 끝(fclose 자리) — 원래 fclose 뒤 한글 은행 적재 =====
hookL:
  sts.l pr,@-r15
  mov.l r8,@-r15
  mov.l r9,@-r15
  mov.l r10,@-r15
  mov.l r11,@-r15
  mov.l #0xd61ac,r0
  jsr @r0
  nop
  mov.l @(48,r15),r8
  mov.l #0x13c,r0
  mov.l @(r0,r15),r9
  tst r8,r8
  bt L_ret
  mov.l #0x44c,r1
  add r8,r1
  mov #0,r2
  mov #18,r3
L_z:
  mov.l r2,@r1
  add #4,r1
  dt r3
  bf L_z
  mov.l #KR_SETS,r10
L_s:
  mov.l @r10,r4
  tst r4,r4
  bt L_ret
  mov r9,r5
  bsr strequ
  nop
  tst r0,r0
  bf L_found
  add #12,r10
  bra L_s
  nop
L_found:
  mov.l @(4,r10),r11
  mov.l @(8,r10),r10
  mov.l #0x490,r0
  mov.l r11,@(r0,r8)
  mov.l #0x450,r9
  add r8,r9
L_b:
  tst r11,r11
  bt L_ret
  mov.l @r10,r4
  mov.l @(4,r10),r5
  mov r8,r6
  bsr bankload
  nop
  mov.l r0,@r9
  add #4,r9
  add #8,r10
  add #-1,r11
  bra L_b
  nop
L_ret:
  mov.l @r15+,r11
  mov.l @r15+,r10
  mov.l @r15+,r9
  mov.l @r15+,r8
  lds.l @r15+,pr
  rts
  nop
.pool
strequ:
  mov.b @r4+,r0
  mov.b @r5+,r1
  cmp/eq r0,r1
  bf se_no
  tst r0,r0
  bf strequ
  mov #1,r0
  rts
  nop
se_no:
  mov #0,r0
  rts
  nop
; ----- bankload(r4 텍스처 이름, r5 표 0x402 B, r6 바탕 글꼴) → r0 은행 글꼴(0 = 실패) -----
bankload:
  sts.l pr,@-r15
  mov.l r8,@-r15
  mov.l r9,@-r15
  mov.l r10,@-r15
  mov r5,r9
  mov r6,r10
  mov.l #0x91990,r0
  jsr @r0
  nop
  tst r0,r0
  bt bl_ret
  mov r0,r8
  mov.l #0x4a0,r4
  mov.l #0xd4020,r0
  jsr @r0
  nop
  tst r0,r0
  bt bl_ret
  mov r0,r5
  mov r0,r1
  mov.l #0x402,r3
bl_c:
  mov.b @r9+,r2
  mov.b r2,@r1
  add #1,r1
  dt r3
  bf bl_c
  mov.l #0x404,r1
  add r5,r1
  mov #0,r0
  mov.b r0,@(0,r1)
  mov.b r0,@(6,r1)
  mov #1,r0
  mov.b r0,@(1,r1)
  mov.b r0,@(4,r1)
  mov.b r0,@(2,r1)
  mov.l r8,@(8,r1)
  add #16,r1
  mov #0,r0
  mov.b r0,@(0,r1)
  mov #4,r0
  mov.b r0,@(6,r1)
  mov #1,r0
  mov.b r0,@(1,r1)
  mov.b r0,@(4,r1)
  mov.b r0,@(2,r1)
  mov.l r8,@(8,r1)
  add #16,r1
  mov #0,r0
  mov.b r0,@(0,r1)
  mov #3,r0
  mov.b r0,@(6,r1)
  mov #1,r0
  mov.b r0,@(1,r1)
  mov.b r0,@(4,r1)
  mov.b r0,@(2,r1)
  mov.l r8,@(8,r1)
  add #16,r1
  mov #0,r0
  mov.b r0,@(0,r1)
  mov #1,r0
  mov.b r0,@(6,r1)
  mov.b r0,@(1,r1)
  mov.b r0,@(4,r1)
  mov.b r0,@(2,r1)
  mov.l r8,@(8,r1)
  mov.l #0x44c,r1
  add r5,r1
  mov.l r10,@r1
  add #4,r1
  mov #0,r2
  mov #17,r3
bl_z:
  mov.l r2,@r1
  add #4,r1
  dt r3
  bf bl_z
  mov r5,r0
bl_ret:
  mov.l @r15+,r10
  mov.l @r15+,r9
  mov.l @r15+,r8
  lds.l @r15+,pr
  rts
  nop
.pool
; ===== hookF: 글꼴 해제(0x73C58 대신) — 은행들 먼저 =====
hookF:
  sts.l pr,@-r15
  mov.l r8,@-r15
  mov.l r9,@-r15
  mov r4,r8
  mov.l #0x44c,r0
  mov.l @(r0,r8),r1
  tst r1,r1
  bf f_self
  mov.l #0x490,r0
  mov.l @(r0,r8),r9
  mov #16,r1
  cmp/hi r1,r9
  bf f_lp
  mov #0,r9
f_lp:
  tst r9,r9
  bt f_self
  add #-1,r9
  mov r9,r0
  shll2 r0
  mov.l #0x450,r1
  add r1,r0
  mov.l @(r0,r8),r4
  tst r4,r4
  bt f_lp
  bsr free1
  nop
  bra f_lp
  nop
f_self:
  mov r8,r4
  bsr free1
  nop
  mov.l @r15+,r9
  mov.l @r15+,r8
  lds.l @r15+,pr
  rts
  nop
free1:
  sts.l pr,@-r15
  mov.l r8,@-r15
  mov r4,r8
  mov.l #0x40c,r0
  mov.l @(r0,r8),r4
  mov.l #0xd50d4,r0
  jsr @r0
  nop
  mov r8,r4
  mov.l #0xd4108,r0
  jsr @r0
  nop
  mov.l @r15+,r8
  lds.l @r15+,pr
  rts
  nop
.pool

; ===== 음성 자막 =====
; hookS1: 0x26EA8(핸들, 이름, …) 입구 — msspeech 핸들이면 원래 함수를 부른 뒤 (버퍼, 자막 항목)을 고리에 기록
hookS1:
  mov.l #0x1421e8,r0
  mov.l @r0,r0
  tst r0,r0
  bt s1_orig
  cmp/eq r4,r0
  bf s1_orig
  sts.l pr,@-r15
  mov.l r8,@-r15
  mov r5,r8
  bsr s1_orig
  nop
  tst r0,r0
  bt s1_ret
  mov.l r0,@-r15
  mov r8,r4
  bsr subfind
  nop
  tst r0,r0
  bt s1_pop
  mov.l #RING,r1
  mov.l @r1,r2
  mov r2,r3
  shll2 r3
  shll r3
  add r1,r3
  mov.l @r15,r4
  mov.l r4,@(4,r3)
  mov.l r0,@(8,r3)
  add #1,r2
  mov #7,r3
  and r3,r2
  mov.l r2,@r1
s1_pop:
  mov.l @r15+,r0
s1_ret:
  mov.l @r15+,r8
  lds.l @r15+,pr
  rts
  nop
s1_orig:
  mov.l r8,@-r15
  mov.l r9,@-r15
  mov.l r10,@-r15
  mov.l r11,@-r15
  mov.l r12,@-r15
  mov.l r13,@-r15
  mov.l #0x26eb4,r0
  jmp @r0
  nop
.pool
; subfind(r4 이름) → r0 자막 항목(0 = 없음): 마지막 \ / 뒤부터 '.' 전까지 소문자 FNV-1a
subfind:
  mov r4,r1
  mov r4,r2
sf_p:
  mov.b @r1+,r0
  tst r0,r0
  bt sf_h0
  cmp/eq #92,r0
  bt sf_set
  cmp/eq #47,r0
  bf sf_p
sf_set:
  mov r1,r2
  bra sf_p
  nop
sf_h0:
  mov.l #0x811c9dc5,r3
  mov.l #0x01000193,r5
sf_h:
  mov.b @r2+,r0
  extu.b r0,r0
  tst r0,r0
  bt sf_find
  cmp/eq #46,r0
  bt sf_find
  mov r0,r6
  add #-65,r6
  mov #26,r7
  cmp/hs r7,r6
  bt sf_x
  add #32,r0
sf_x:
  xor r0,r3
  mul.l r5,r3
  sts macl,r3
  bra sf_h
  nop
sf_find:
  mov.l #SUBTAB,r1
  mov.l @r1+,r2
sf_l:
  tst r2,r2
  bt sf_no
  mov.l @r1,r0
  cmp/eq r3,r0
  bt sf_yes
  add #8,r1
  add #-1,r2
  bra sf_l
  nop
sf_yes:
  mov.l @(4,r1),r0
  rts
  nop
sf_no:
  mov #0,r0
  rts
  nop
.pool
; hookP: 0x2B5FC(버퍼, …) 재생 입구 — 고리에서 버퍼를 찾으면 시작 시각·항목 기록, 그다음 원래 함수
hookP:
  mov.l r4,@-r15
  mov.l r5,@-r15
  mov.l r6,@-r15
  sts.l pr,@-r15
  mov.l #RING,r1
  mov.l @r1,r2
  mov #8,r3
p_l:
  add #-1,r2
  mov #7,r0
  and r0,r2
  mov r2,r0
  shll2 r0
  shll r0
  add r1,r0
  mov.l @(4,r0),r5
  cmp/eq r4,r5
  bt p_hit
  dt r3
  bf p_l
  bra p_done
  nop
p_hit:
  mov.l @(8,r0),r5
  mov #0,r6
  mov.l r6,@(4,r0)
  mov.l r5,@-r15
  mov.l #0xfa074,r0
  mov.l @r0,r0
  jsr @r0
  nop
  mov.l @r15+,r5
  mov.l #CUR,r1
  mov.l r0,@(4,r1)
  mov.l r5,@r1
p_done:
  lds.l @r15+,pr
  mov.l @r15+,r6
  mov.l @r15+,r5
  mov.l @r15+,r4
  mov.l r8,@-r15
  mov.l r9,@-r15
  mov.l r10,@-r15
  mov.l r11,@-r15
  mov.l r12,@-r15
  mov.l r13,@-r15
  mov.l #0x2b608,r0
  jmp @r0
  nop
.pool
; hookH: HUD 메시지 자리 색 설정 0xD3728 대신 — 원래 함수 뒤 자막(space3, 그림자 + 글자, 가운데)
hookH:
  sts.l pr,@-r15
  mov.l r8,@-r15
  mov.l r9,@-r15
  mov.l r10,@-r15
  mov.l #0xd3728,r0
  jsr @r0
  nop
  mov.l #CUR,r8
  mov.l @r8,r9
  tst r9,r9
  bt h_ret
  mov.l #0xfa074,r0
  mov.l @r0,r0
  jsr @r0
  nop
  mov.l @(4,r8),r1
  sub r1,r0
  mov.l @r9,r1
  cmp/hs r1,r0
  bt h_ret
  mov.l @(4,r9),r2
  mov r9,r1
  add #8,r1
h_pg:
  add #-1,r2
  tst r2,r2
  bt h_draw
  mov.l @(12,r1),r3
  cmp/hs r3,r0
  bf h_draw
  add #12,r1
  bra h_pg
  nop
h_draw:
  mov r1,r10
  mov.l #0x139a98,r0
  mov.l @r0,r9
  tst r9,r9
  bt h_ret
  add #-32,r15
  mov.l @(8,r10),r4
  mov.l #0x141,r5
  mov.l @(4,r10),r6
  add #1,r6
  mov r9,r7
  mov #0,r0
  mov.l r0,@(16,r15)
  mov.l #SHADOW,r0
  mov.l r0,@(20,r15)
  mov #0x44,r0
  mov.l r0,@(24,r15)
  mov.l #0x73ce8,r0
  jsr @r0
  nop
  mov.l @(8,r10),r4
  mov.l #0x140,r5
  mov.l @(4,r10),r6
  mov r9,r7
  mov #0,r0
  mov.l r0,@(16,r15)
  mov.l #TEXTCOL,r0
  mov.l r0,@(20,r15)
  mov #0x44,r0
  mov.l r0,@(24,r15)
  mov.l #0x73ce8,r0
  jsr @r0
  nop
  add #32,r15
h_ret:
  mov.l @r15+,r10
  mov.l @r15+,r9
  mov.l @r15+,r8
  lds.l @r15+,pr
  rts
  nop
.pool
'''


def build_data(base):
    """자료 = 벌 표(이름·은행 수·목록) + 이름 문자열 + 은행 목록(텍스처 이름, 표) + 표들"""
    cm = json.load(open(os.path.join(ROOT, 'work', 'font', 'charmap.json'), encoding='utf-8'))
    nb = (len(cm['order']) + cm['bank'] - 1) // cm['bank']; assert nb <= 16
    tabs = {s: open(os.path.join(ROOT, 'work', 'font', s, 'tables.bin'), 'rb').read() for s in SETS}
    for s in SETS: assert len(tabs[s]) == nb * 0x402, s
    d = bytearray(); fix = []                                  # (자료 안 위치, 나중 채울 라벨)
    sets_at = 0; d += bytes(12 * (len(SETS) + 1))
    names = {}
    def put_str(t):
        nonlocal d
        at = len(d); d += t.encode() + b'\0'; d += bytes((-len(d)) % 4); return at
    for s in SETS: names[s] = put_str(s)
    texn = {(s, b): put_str(texname(s, b)) for s in SETS for b in range(nb)}
    lists = {}
    for s in SETS:
        lists[s] = len(d); d += bytes(8 * nb)
    tab_at = {}
    for s in SETS:
        for b in range(nb):
            tab_at[(s, b)] = len(d); d += tabs[s][b * 0x402:(b + 1) * 0x402]
        d += bytes((-len(d)) % 4)
    for i, s in enumerate(SETS):
        struct.pack_into('<III', d, sets_at + 12 * i, base + names[s], nb, base + lists[s])
        for b in range(nb):
            struct.pack_into('<II', d, lists[s] + 8 * b, base + texn[(s, b)], base + tab_at[(s, b)])
    return bytes(d), base + sets_at, nb


def texname(s, b): return 'kr%02d_%s' % (b, s)


def check_sites(pe, ranges):
    """덮어쓴 바이트 범위로 «들어오는» 분기·PC 상대 리터럴 읽기(시작 주소 제외) 0 검사 — .text 전수"""
    E = pe.b; secs = pe.secs(); n, vs, ra, rs, ro = secs[0]; va0 = pe.ib + ra; bad = []
    for o in range(0, vs, 2):
        a = va0 + o; w = struct.unpack_from('<H', E, ro + o)[0]; tg = []
        if w >> 12 in (0xA, 0xB):
            d = w & 0xfff; d -= 0x1000 if d & 0x800 else 0; tg = [a + 4 + 2 * d]
        elif w >> 8 in (0x89, 0x8B, 0x8D, 0x8F):
            d = w & 0xff; d -= 0x100 if d & 0x80 else 0; tg = [a + 4 + 2 * d]
        elif w >> 12 == 0x9: tg = [a + 4 + 2 * (w & 0xff), a + 5 + 2 * (w & 0xff)]
        elif w >> 12 == 0xD: b = (a & ~3) + 4 + 4 * (w & 0xff); tg = [b, b + 1, b + 2, b + 3]
        elif w >> 8 == 0xC7: b = (a & ~3) + 4 + 4 * (w & 0xff); tg = []          # mova = 주소만
        for t in tg:
            for s, e, ok in ranges:
                if s <= t < e and not (t == s and ok) and not (s <= a < e): bad.append('%x → %x (%x~%x)' % (a, t, s, e))
    return bad


def main():
    pe = PE(open(SRC, 'rb').read())
    data, sets_va, nb = build_data(KR_VA)
    import build_subs
    sub_va = (KR_VA + len(data) + 31) & ~31
    sdata, slab, _ = build_subs.build(sub_va)
    data = data + bytes(sub_va - KR_VA - len(data)) + sdata
    code_va = (KR_VA + len(data) + 31) & ~31
    asm = CODE.replace('KR_SETS', hex(sets_va))
    for k in ['SUBTAB', 'RING', 'CUR', 'SHADOW', 'TEXTCOL']: asm = asm.replace('#' + k + ',', '#' + hex(slab[k]) + ',')
    code = A.assemble(asm, code_va); n = A.verify(code, code_va)
    L = A.LABELS
    sec = bytearray(data) + bytes(code_va - KR_VA - len(data)) + code
    pe.add_section(b'.kr', KR_VA, bytes(sec))
    # --- 고치기 ---
    patches = []; ranges = []
    def put(va, b, entry=True):
        o = pe.off(va); patches.append((va, bytes(pe.b[o:o + len(b)]), b)); pe.b[o:o + len(b)] = b
        ranges.append((va, va + len(b), entry))
    # 리터럴 사용처가 한 곳뿐인지
    def lit_users(lit, size):
        E = pe.b; n, vs, ra, rs, ro = pe.secs()[0]; va0 = pe.ib + ra; u = []
        for o in range(0, vs, 2):
            a = va0 + o; w = struct.unpack_from('<H', E, ro + o)[0]
            if size == 2 and w >> 12 == 0x9 and a + 4 + 2 * (w & 0xff) == lit: u.append(a)
            if size == 4 and w >> 12 == 0xD and (a & ~3) + 4 + 4 * (w & 0xff) == lit: u.append(a)
        return u
    assert lit_users(0x73AF0, 2) == [0x739E2], lit_users(0x73AF0, 2)
    assert lit_users(0x73B24, 4) == [0x73ABA], lit_users(0x73B24, 4)
    assert struct.unpack_from('<H', pe.b, pe.off(0x73AF0))[0] == 0x44C
    assert struct.unpack_from('<I', pe.b, pe.off(0x73B24))[0] == 0xD61AC
    put(0x73AF0, struct.pack('<H', 0x4A0), False)
    put(0x73B24, struct.pack('<I', L['hookL']), False)
    assert lit_users(0x8D8F8, 4) == [0x8D7FA] and struct.unpack_from('<I', pe.b, pe.off(0x8D8F8))[0] == 0xD3728
    put(0x8D8F8, struct.pack('<I', L['hookH']), False)
    for va, lab in [(0x73C58, 'hookF'), (0x73D6C, 'hookW'), (0x74032, 'hookA'), (0x740E8, 'hookD'), (0x74934, 'kwidth'),
                    (0x26EA8, 'hookS1'), (0x2B5FC, 'hookP')]:
        put(va, jump_stub(va, L[lab]))
    bad = check_sites(pe, [r for r in ranges if r[2]])
    assert not bad, '덮어쓴 자리로 들어오는 참조:\n' + '\n'.join(bad)
    # 원본 기대 바이트(덮기 전) 확인 — 원본이 다른 판이면 멈춤
    exp = {0x73C58: '224f411ff07ff551', 0x73D6C: 'f751fa522c311061', 0x74032: 'f758fc511c388068', 0x740E8: 'f752fa533c322062', 0x74934: '224f521f411fdc7f',
           0x26EA8: '862f962fa62fb62f', 0x2B5FC: '862f962fa62fb62f'}
    for va, old, new in patches:
        if va in exp: assert old[:8].hex() == exp[va], (hex(va), old[:8].hex())
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    open(OUT, 'wb').write(pe.b)
    print('새 구역 .kr', hex(KR_VA), '자료', len(data), 'B · 코드', len(code), 'B @', hex(code_va), '· 검산', n, '명령 통과 · 은행', nb)
    for k in ['hookD', 'hookA', 'hookW', 'kwidth', 'hookL', 'hookF', 'swfont', 'bankload', 'hookS1', 'hookP', 'hookH', 'subfind']: print('  %-8s %x' % (k, L[k]))
    for va, old, new in patches: print('  고침 %x: %s → %s' % (va, old.hex(), new.hex()))
    print('→', OUT)


if __name__ == '__main__':
    main()
