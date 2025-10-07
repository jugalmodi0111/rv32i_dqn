import random
import csv
import os
import time
import threading
import argparse
from typing import Optional

# ---------- helper functions for encoding ----------
def u32(x: int) -> int:
    return x & 0xFFFFFFFF

def signed_to_nbits(value: int, bits: int) -> int:
    mask = (1 << bits) - 1
    return value & mask

def make_r_type(funct7: int, rs2: int, rs1: int, funct3: int, rd: int, opcode: int = 0x33) -> int:
    return u32((funct7 << 25) | (rs2 << 20) | (rs1 << 15) | (funct3 << 12) | (rd << 7) | opcode)

def make_i_type(imm12: int, rs1: int, funct3: int, rd: int, opcode: int = 0x13) -> int:
    imm = signed_to_nbits(imm12, 12)
    return u32((imm << 20) | (rs1 << 15) | (funct3 << 12) | (rd << 7) | opcode)

def make_s_type(imm12: int, rs2: int, rs1: int, funct3: int, opcode: int = 0x23) -> int:
    imm = signed_to_nbits(imm12, 12)
    imm_11_5 = (imm >> 5) & 0x7F
    imm_4_0  = imm & 0x1F
    return u32((imm_11_5 << 25) | (rs2 << 20) | (rs1 << 15) | (funct3 << 12) | (imm_4_0 << 7) | opcode)

def make_b_type(imm13: int, rs2: int, rs1: int, funct3: int, opcode: int = 0x63) -> int:
    imm = signed_to_nbits(imm13, 13)
    bit_12    = (imm >> 12) & 0x1
    bits_10_5 = (imm >> 5) & 0x3F
    bits_4_1  = (imm >> 1) & 0xF
    bit_11    = (imm >> 11) & 0x1
    return u32((bit_12 << 31) | (bits_10_5 << 25) | (rs2 << 20) | (rs1 << 15) |
               (funct3 << 12) | (bits_4_1 << 8) | (bit_11 << 7) | opcode)

def make_u_type(imm20: int, rd: int, opcode: int) -> int:
    imm = signed_to_nbits(imm20, 20)
    return u32((imm << 12) | (rd << 7) | opcode)

def make_j_type(imm21: int, rd: int, opcode: int = 0x6F) -> int:
    imm = signed_to_nbits(imm21, 21)
    bit20     = (imm >> 20) & 0x1
    bits10_1  = (imm >> 1) & 0x3FF
    bit11     = (imm >> 11) & 0x1
    bits19_12 = (imm >> 12) & 0xFF
    return u32((bit20 << 31) | (bits10_1 << 21) | (bit11 << 20) |
               (bits19_12 << 12) | (rd << 7) | opcode)

# ---------- small helpers ----------
def reg5() -> int:
    return random.randrange(0, 32)

def small_imm12() -> int:
    return random.randrange(0, 1 << 12)

# ---------- generator implementations (weights match reference) ----------
W_R   = 24
W_I   = 25
W_B   = 15
W_S   = 11
W_L   = 15
W_JU  = 10

# Split J/JALR vs U so U is treated as non-control flow and J/JALR as control flow
W_J   = W_JU // 2   # weight for J/JALR
W_U   = W_JU - W_J  # weight for U-type (AUIPC/LUI)

# Gate: allow control-flow (B/J) only every Nth instruction to reduce disruption
CONTROL_SLOT_EVERY = 6  # at most ~1 in 6 will be control (subject to weights)

# One-time coverage assists to close specific bins without skewing long-run weights
_NEED_ILLEGAL_SHIFT_ONCE = True  # I-type shift immediate with illegal funct7
_NEED_BGE_ONCE = True            # One B-type with funct3=101 (BGE)
_NEED_JAL_ONCE = True            # One J-type JAL (opcode 1101111)

# ---------- PC-aware immediate helpers ----------
def _align_down(x: int, align: int) -> int:
    return x - (x % align)

def _align_to(x: int, align: int) -> int:
    r = x % align
    return x if r == 0 else (x + (align - r))

def _choose_pc_relative_offset(pc: int, total_bytes: int, min_off: int, max_off: int, align: int = 4) -> int:
    """
    Choose a PC-relative byte offset such that:
    - target = pc + offset stays within [0, total_bytes-4]
    - offset within [min_off, max_off]
    - offset aligned to 'align'
    - offset != 0 when possible
    Returns an aligned byte offset (can be negative).
    """
    # Constrain by memory bounds
    lo_bound = -pc
    hi_bound = (total_bytes - 4) - pc
    lo = max(min_off, lo_bound)
    hi = min(max_off, hi_bound)
    if lo > hi:
        # Fallback to nearest in-bounds small step
        if hi_bound >= align:
            return _align_down(min(hi_bound, 4), align)
        elif lo_bound <= -align:
            return -_align_down(min(-lo_bound, 4), align)
        else:
            return 0
    # Sample a target PC uniformly in allowed range, then compute offset
    tgt_min = _align_to(pc + lo, align)
    tgt_max = _align_down(pc + hi, align)
    if tgt_min > tgt_max:
        # If alignment knocked it out, try nudging toward pc
        tgt_min = _align_down(pc + lo + align - 1, align)
        tgt_max = _align_down(pc + hi, align)
        if tgt_min > tgt_max:
            return 0
    # Avoid choosing pc itself if there is room
    candidates = []
    # Try up to a few samples to avoid zero offset
    for _ in range(3):
        if tgt_min == tgt_max:
            tgt = tgt_min
        else:
            steps = ((tgt_max - tgt_min) // align) + 1
            k = random.randrange(0, steps)
            tgt = tgt_min + k * align
        off = tgt - pc
        if off != 0:
            return off
def gen_r_type() -> int:
    funct3 = random.randrange(0, 8)
    funct7 = 0x00 if random.randrange(0,10) < 8 else 0x20
    rd = reg5(); rs1 = reg5(); rs2 = reg5()
    return make_r_type(funct7, rs2, rs1, funct3, rd, opcode=0x33)

def gen_i_type_alu() -> int:
    global _NEED_ILLEGAL_SHIFT_ONCE
    rd = reg5(); rs1 = reg5()

    # Guarantee one illegal shift-immediate encoding to cover cp_funct7_imm.fun7_illegal
    if _NEED_ILLEGAL_SHIFT_ONCE:
        _NEED_ILLEGAL_SHIFT_ONCE = False
        funct3 = random.choice([0b001, 0b101])  # SLLI or SRLI/SRAI encodings
        shamt = random.randrange(0, 32)
        # Pick a funct7 value that's neither 0x00 nor 0x20
        illegal_f7_choices = [1, 2, 3, 4, 5, 6, 7, 0x21, 0x22, 0x3F]
        funct7 = random.choice(illegal_f7_choices)
        imm12 = (funct7 << 5) | shamt
        return make_i_type(imm12, rs1, funct3, rd, opcode=0x13)

    funct3 = random.randrange(0, 8)
    if funct3 in (0b001, 0b101):
        shamt = random.randrange(0, 32)
        funct7 = 0x00 if random.randrange(0,10) < 8 else 0x20
        imm12 = (funct7 << 5) | shamt
        return make_i_type(imm12, rs1, funct3, rd, opcode=0x13)
    else:
        imm12 = small_imm12()
        return make_i_type(imm12, rs1, funct3, rd, opcode=0x13)

def gen_load_type() -> int:
    load_choices = [0b000, 0b001, 0b010, 0b100, 0b101]
    funct3 = random.choice(load_choices)
    rd = reg5(); rs1 = reg5(); imm12 = small_imm12()
    return make_i_type(imm12, rs1, funct3, rd, opcode=0x03)

def gen_s_type() -> int:
    store_choices = [0b000, 0b001, 0b010]
    funct3 = random.choice(store_choices)
    rs1 = reg5(); rs2 = reg5(); imm12 = small_imm12()
    return make_s_type(imm12, rs2, rs1, funct3, opcode=0x23)

def gen_b_type(pc: int, total_bytes: int) -> int:
    """Generate a B-type instruction that won't interfere with coverage.
    Creates 'safe' branches that either:
    1. Branch to next instruction (offset +4) - effectively a NOP
    2. Use register combinations that make branch condition unlikely to be taken
    3. Small backward jumps that don't skip many instructions
    """
    # Strategy: Generate branches that are unlikely to be taken during coverage testing
    # or that branch to safe nearby locations
    
    # Make branches behave like no-ops for control flow: prefer target = PC + 4
    # This preserves coverage (opcode/funct bins) without disrupting execution stream.
    prefer_nop = True
    if prefer_nop:
        off = 4
    else:
        branch_strategy = random.randrange(0, 3)
        if branch_strategy == 0:
            # Safe forward branch: target next instruction (PC + 4)
            off = 4
        elif branch_strategy == 1:
            # Small backward branch to a nearby previous instruction (won't hurt coverage much)
            max_back = min(16, pc)  # at most 4 instructions back
            off = -random.choice([4, 8, 12, 16]) if max_back >= 4 else 4
        else:
            # Conservative forward branch within a small window
            off = random.choice([4, 8, 12, 16])
    
    # Ensure the offset is within bounds and properly aligned
    off = max(-4096, min(+4094, off))
    off = _align_down(off, 2)  # ensure even (ISA guarantees imm[0]=0)
    
    # Use register combinations that make the branch unlikely to be taken
    # Strategy: often use same register for both operands with inequality conditions
    # Choose conditions that are either predictably not taken or don't matter when off=+4
    # Use same register with BNE/BLT/... yields not taken; with BEQ yields taken to +4 (still next)
    global _NEED_BGE_ONCE
    if _NEED_BGE_ONCE:
        _NEED_BGE_ONCE = False
        reg = reg5()
        rs1, rs2 = reg, reg
        funct3 = 0b101  # BGE
    else:
        br_type = random.randrange(0, 3)
        if br_type == 0:
            reg = reg5()
            rs1, rs2 = reg, reg
            funct3 = random.choice([0b001, 0b100, 0b101, 0b110, 0b111])  # ≠, <, ≥, <u, ≥u -> not taken
        elif br_type == 1:
            rs1, rs2 = 0, 0
            funct3 = 0b000  # BEQ (taken to pc+4) -> still next instruction
        else:
            rs1, rs2 = reg5(), reg5()
            funct3 = random.choice([0b000, 0b001, 0b100, 0b101, 0b110, 0b111])
    
    imm13 = signed_to_nbits(off, 13)
    return make_b_type(imm13, rs2, rs1, funct3, opcode=0x63)

def gen_u_type() -> int:
    # U-type (non-control): AUIPC or LUI
    if random.randrange(0, 2) == 0:
        rd = reg5(); imm20 = random.randrange(0, 1 << 20)
        return make_u_type(imm20, rd, opcode=0x17)  # AUIPC
    else:
        rd = reg5(); imm20 = random.randrange(0, 1 << 20)
        return make_u_type(imm20, rd, opcode=0x37)  # LUI

def gen_jump_type(pc: int) -> int:
    """Generate Jump family (JAL/JALR) as control flow but behave like no-ops for coverage.
    - JAL: target = PC + 4
    - JALR: rs1 = x0, imm = PC + 4 (absolute jump to next instruction)
    """
    global _NEED_JAL_ONCE
    if _NEED_JAL_ONCE:
        _NEED_JAL_ONCE = False
        off = 4
        off = _align_down(off, 2)
        imm21 = signed_to_nbits(off, 21)
        rd = 0 if random.randrange(0, 3) == 0 else reg5()
        return make_j_type(imm21, rd, opcode=0x6F)

    # Prefer JAL over JALR to avoid absolute jumps, but both are generated.
    if random.randrange(0, 5) != 0:  # 80% JAL, 20% JALR
        off = 4
        off = _align_down(off, 2)
        imm21 = signed_to_nbits(off, 21)
        rd = 0 if random.randrange(0, 3) == 0 else reg5()
        return make_j_type(imm21, rd, opcode=0x6F)
    else:
        rd = 0  # avoid modifying RA
        rs1 = 0 # x0 base -> absolute target = imm12
        imm_abs = pc + 4  # jump to next instruction
        imm12 = signed_to_nbits(imm_abs, 12)
        return make_i_type(imm12, rs1, 0b000, rd, opcode=0x67)

def gen_inst(iter_index: int = 0, total_count: Optional[int] = None, coverage_safe: bool = True) -> int:
    # Compute PC context if available
    total_bytes = (total_count or 0) * 4
    pc = iter_index * 4

    # Two-tier selection: first non-control (R/I-ALU/S/L/U), then control (B/J)
    base_total = W_R + W_I + W_S + W_L + W_U
    ctrl_total = W_B + W_J
    total = base_total + (0 if (not coverage_safe) else ctrl_total)

    # Gate control-flow frequency to minimize coverage disruption
    control_allowed = coverage_safe and (CONTROL_SLOT_EVERY > 0) and ((iter_index % CONTROL_SLOT_EVERY) == (CONTROL_SLOT_EVERY - 1))

    # If coverage_safe is False, disable branches/jumps entirely
    if not coverage_safe or not control_allowed:
        # Only pick from base group
        safe_pick = random.randrange(0, base_total)
        if safe_pick < W_R:
            return gen_r_type()
        safe_pick -= W_R
        if safe_pick < W_I:
            return gen_i_type_alu()
        safe_pick -= W_I
        if safe_pick < W_S:
            return gen_s_type()
        safe_pick -= W_S
        if safe_pick < W_L:
            return gen_load_type()
        safe_pick -= W_L
        return gen_u_type()

    # When control is allowed, pick across both groups according to weights
    # If we still need a JAL once, force a jump on the first available control slot
    global _NEED_JAL_ONCE
    if control_allowed and _NEED_JAL_ONCE:
        return gen_jump_type(pc)

    pick = random.randrange(0, base_total + ctrl_total)
    if pick < W_R:
        return gen_r_type()
    pick -= W_R
    if pick < W_I:
        return gen_i_type_alu()
    pick -= W_I
    if pick < W_S:
        return gen_s_type()
    pick -= W_S
    if pick < W_L:
        return gen_load_type()
    pick -= W_L
    if pick < W_U:
        return gen_u_type()
    pick -= W_U
    if pick < W_B:
        return gen_b_type(pc, total_bytes)
    pick -= W_B
    # Remaining weight -> Jumps (JAL/JALR)
    return gen_jump_type(pc)

def instruction_generator():
    # Get user input for number of instructions
    while True:
        try:
            numInstructions = int(input("Enter the number of instructions to generate: "))
            if numInstructions <= 0:
                print("Please enter a positive number.")
                continue
            break
        except ValueError:
            print("Please enter a valid integer.")
    
    filename = "instructions.txt"  # Name of the output file
    
    print(f"Generating {numInstructions} instructions...")
    
    # Open the file for writing
    with open(filename, 'w') as file:
        # Generate and store the instructions
        for i in range(numInstructions):
            # Generate instruction using new system
            hex_value = gen_inst(i, numInstructions, coverage_safe=True)
            file.write(f"{hex_value:08x}\n")
    
    print(f"Instructions generated and saved to {filename}")

def get_testbench_coverage_percentage(csv_file_path):
    """
    Reads the CSV file and extracts the coverage percentage for Functional coverage.
    Returns the percentage as a float, or None if not found.
    """
    try:
        with open(csv_file_path, 'r', newline='', encoding='utf-8') as csvfile:
            reader = csv.reader(csvfile)
            for row in reader:
                if len(row) >= 5 and row[3] == 'Functional':
                    # Extract percentage from "0.0%" format
                    coverage_str = row[4].strip()
                    if coverage_str.endswith('%'):
                        return float(coverage_str[:-1])
        return None
    except (FileNotFoundError, ValueError, IndexError) as e:
        print(f"Error reading CSV file: {e}")
        return None

def generate_instruction_batch(batch_size=50):
    """
    Generates a batch of instructions and appends them to the instructions.txt file.
    """
    filename = "instructions.txt"
    
    # Check if file exists to determine if we should append or create
    file_exists = os.path.exists(filename)
    mode = 'a' if file_exists else 'w'
    
    with open(filename, mode) as file:
        # Get the current instruction count to continue numbering
        current_count = 0
        if file_exists:
            with open(filename, 'r') as read_file:
                current_count = sum(1 for line in read_file if line.strip())
        
        # Generate batch of instructions
        for i in range(current_count, current_count + batch_size):
            # Generate instruction using new system
            hex_value = gen_inst(i, current_count + batch_size, coverage_safe=True)
            file.write(f"{hex_value:08x}\n")
    
    print(f"Generated {batch_size} instructions and appended to {filename}")

def monitor_csv_and_generate():
    """
    Monitors the CSV file for changes and generates instructions until 
    testbench coverage reaches 100%.
    """
    csv_file_path = "cov_data.csv"
    check_interval = 2  # Check every 2 seconds
    batch_size = 50     # Generate 50 instructions per batch
    stagnation_timeout = 30  # Generate instructions after 30 seconds of no change
    
    if not os.path.exists(csv_file_path):
        print(f"Error: CSV file '{csv_file_path}' not found!")
        return
    
    print("Starting CSV monitoring for Functional coverage...")
    print("Will generate instructions until Functional coverage reaches 100%")
    
    # Get initial coverage to track changes
    last_coverage = get_testbench_coverage_percentage(csv_file_path)
    if last_coverage is None:
        print("Could not read initial coverage from CSV file")
        return
    
    print(f"Initial Functional coverage: {last_coverage}%")
    
    # Initialize stagnation tracking
    last_change_time = time.time()
    
    # Generate initial instructions if coverage is less than 100%
    if last_coverage < 100.0:
        print(f"Initial coverage is {last_coverage}%, generating initial 50 instructions...")
        generate_instruction_batch(batch_size)
        last_change_time = time.time()  # Reset timer after generating instructions
    else:
        print("Initial coverage is already 100%, no initial generation needed.")
    
    while True:
        try:
            time.sleep(check_interval)
            
            # Check current coverage
            current_coverage = get_testbench_coverage_percentage(csv_file_path)
            
            if current_coverage is None:
                print("Could not read Functional coverage from CSV file")
                continue
            
            # Only act if coverage has changed
            if current_coverage != last_coverage:
                print(f"Coverage changed from {last_coverage}% to {current_coverage}%")
                
                # Handle different coverage change scenarios
                if current_coverage >= 100.0:
                    print("Functional coverage reached 100%! Stopping instruction generation.")
                    break
                elif current_coverage < last_coverage:
                    print(f"Coverage decreased (was {last_coverage}%, now {current_coverage}%)")
                    print(f"Generating 50 more instructions to improve coverage...")
                    generate_instruction_batch(batch_size)
                elif current_coverage > last_coverage:
                    print(f"Coverage increased (was {last_coverage}%, now {current_coverage}%)")
                    if current_coverage < 100.0:
                        print(f"Still below 100%, generating 50 more instructions...")
                        generate_instruction_batch(batch_size)
                else:
                    # This shouldn't happen since we check for change above, but just in case
                    print(f"Coverage unchanged at {current_coverage}%, continuing to monitor...")
                
                last_coverage = current_coverage
                last_change_time = time.time()  # Reset stagnation timer when coverage changes
            else:
                # Coverage hasn't changed - check for stagnation
                time_since_change = time.time() - last_change_time
                if current_coverage < 100.0 and time_since_change >= stagnation_timeout:
                    print(f"Coverage stuck at {current_coverage}% for {stagnation_timeout} seconds.")
                    print(f"Generating 50 more instructions to break stagnation...")
                    generate_instruction_batch(batch_size)
                    last_change_time = time.time()  # Reset timer after generating instructions
            
        except KeyboardInterrupt:
            print("\nMonitoring stopped by user")
            break
        except Exception as e:
            print(f"Error during monitoring: {e}")
            time.sleep(check_interval)

def instruction_generator_with_monitoring():
    """
    Enhanced instruction generator that monitors CSV file and generates 
    instructions based on testbench coverage.
    """
    print("=== Enhanced Instruction Generator ===")
    print("This generator will:")
    print("1. Monitor 'cov_data.csv' for changes")
    print("2. Check testbench coverage percentage")
    print("3. Generate 50 instructions when coverage changes (if < 100%)")
    print("4. Append new instructions to existing 'instructions.txt'")
    print("5. Stop when coverage reaches 100%")
    print()
    
    # Check if instructions.txt exists
    if not os.path.exists("instructions.txt"):
        print("No existing instructions.txt found.")
        print("Instructions will be generated when coverage changes.")
    else:
        with open("instructions.txt", "r") as f:
            existing_count = len(f.readlines())
        print(f"Found existing instructions.txt with {existing_count} instructions.")
        print("New instructions will be appended when coverage changes.")
    print()
    
    # Start monitoring
    monitor_csv_and_generate()

if __name__ == "__main__":
    print("Choose instruction generation mode:")
    print("1. Original mode - Generate custom number of instructions")
    print("2. Enhanced mode - Monitor CSV and generate until 100% coverage")
    
    try:
        choice = input("Enter your choice (1 or 2): ").strip()
        
        if choice == "1":
            print("Running original instruction generator...")
            instruction_generator()
        elif choice == "2":
            print("Running enhanced instruction generator with CSV monitoring...")
            instruction_generator_with_monitoring()
        else:
            print("Invalid choice. Running enhanced mode by default...")
            instruction_generator_with_monitoring()
            
    except KeyboardInterrupt:
        print("\nProgram interrupted by user")
    except Exception as e:
        print(f"An error occurred: {e}")
