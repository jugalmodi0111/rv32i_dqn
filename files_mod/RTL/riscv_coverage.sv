`timescale 1ns / 1ps

// RISC-V RV32I Functional Coverage Package
class riscv_coverage;

  // Functional Coverage for R-Type Instructions
  covergroup r_type_cg @(posedge testbench.clk);
    option.per_instance = 1;
    
    // Coverpoint for the opcode, to ensure we only cover R-type
    cp_opcode: coverpoint testbench.uut.core_top.Instr[6:0] {
      bins r_type = {7'b0110011};
    }
    
    // Coverpoints for funct3 and funct7, conditioned on it being an R-type instruction
    cp_funct3: coverpoint testbench.uut.core_top.Instr[14:12] iff (testbench.uut.core_top.Instr[6:0] == 7'b0110011) {
      bins add_sub = {3'b000}; // ADD/SUB (differentiated by funct7)
      bins sll     = {3'b001}; // SLL
      bins slt     = {3'b010}; // SLT
      bins sltu    = {3'b011}; // SLTU
      bins xor_op  = {3'b100}; // XOR
      bins srl_sra = {3'b101}; // SRL/SRA
      bins or_op   = {3'b110}; // OR
      bins and_op  = {3'b111}; // AND
    }

    cp_funct7: coverpoint testbench.uut.core_top.Instr[31:25] iff (testbench.uut.core_top.Instr[6:0] == 7'b0110011) {
      bins add_etc = {7'b0000000}; // ADD, SLL, SLT, SLTU, XOR, SRL, OR, AND
      bins sub_sra = {7'b0100000}; // SUB, SRA
    }


  endgroup

  // Functional Coverage for I-Type Instructions
  covergroup i_type_cg @(posedge testbench.clk);
    option.per_instance = 1;
    
    // Coverpoint for I-type opcodes
    cp_opcode: coverpoint testbench.uut.core_top.Instr[6:0] {
      bins i_type_alu  = {7'b0010011}; // I-type ALU operations (ADDI, SLTI, etc.)
      bins i_type_load = {7'b0000011}; // Load instructions (LW, LH, LB, etc.)
      bins i_type_jalr = {7'b1100111}; // JALR instruction
    }
    
    // Coverpoints for funct3, conditioned on different I-type instruction types
    cp_funct3_alu: coverpoint testbench.uut.core_top.Instr[14:12] iff (testbench.uut.core_top.Instr[6:0] == 7'b0010011) {
      bins addi  = {3'b000}; // ADDI
      bins slli  = {3'b001}; // SLLI (shift left logical immediate)
      bins slti  = {3'b010}; // SLTI
      bins sltiu = {3'b011}; // SLTIU
      bins xori  = {3'b100}; // XORI
      bins srli_srai = {3'b101}; // SRLI/SRAI (shift right logical/arithmetic immediate)
      bins ori   = {3'b110}; // ORI
      bins andi  = {3'b111}; // ANDI
    }

    cp_funct3_load: coverpoint testbench.uut.core_top.Instr[14:12] iff (testbench.uut.core_top.Instr[6:0] == 7'b0000011) {
      bins lb  = {3'b000}; // Load Byte
      bins lh  = {3'b001}; // Load Halfword
      bins lw  = {3'b010}; // Load Word
      bins lbu = {3'b100}; // Load Byte Unsigned
      bins lhu = {3'b101}; // Load Halfword Unsigned
    }

    // Additional coverpoint for funct7 on I-type shift immediates (SLLI/SRLI/SRAI)
    cp_funct7_imm: coverpoint testbench.uut.core_top.Instr[31:25]
                    iff (testbench.uut.core_top.Instr[6:0] == 7'b0010011 &&
                         (testbench.uut.core_top.Instr[14:12] == 3'b001 || testbench.uut.core_top.Instr[14:12] == 3'b101)) {
      bins fun7_zero     = {7'b0000000};
      bins fun7_0100000  = {7'b0100000};
      // Explicit bin for all other funct7 values (illegal for shift immediates)
      bins fun7_illegal  = {[7'b0000001:7'b0011111], [7'b0100001:7'b1111111]};
    }

  endgroup

  // Functional Coverage for S-Type Instructions (Store)
  covergroup s_type_cg @(posedge testbench.clk);
    option.per_instance = 1;
    
    // Coverpoint for S-type opcode
    cp_opcode: coverpoint testbench.uut.core_top.Instr[6:0] {
      bins s_type = {7'b0100011}; // Store instructions
    }
    
    // Coverpoints for funct3 (store width)
    cp_funct3: coverpoint testbench.uut.core_top.Instr[14:12] iff (testbench.uut.core_top.Instr[6:0] == 7'b0100011) {
      bins sb = {3'b000}; // Store Byte
      bins sh = {3'b001}; // Store Halfword
      bins sw = {3'b010}; // Store Word
    }

  
  // Cross with opcode is redundant (cp_funct3 already iff opcode==store); removed for simplicity

  endgroup

  // Functional Coverage for B-Type Instructions (Branch)
  covergroup b_type_cg @(posedge testbench.clk);
    option.per_instance = 1;
    
    // Coverpoint for B-type opcode
    cp_opcode: coverpoint testbench.uut.core_top.Instr[6:0] {
      bins b_type = {7'b1100011}; // Branch instructions
    }
    
    // Coverpoints for funct3 (branch condition)
    cp_funct3: coverpoint testbench.uut.core_top.Instr[14:12] iff (testbench.uut.core_top.Instr[6:0] == 7'b1100011) {
      bins beq  = {3'b000}; // Branch if Equal
      bins bne  = {3'b001}; // Branch if Not Equal
      bins blt  = {3'b100}; // Branch if Less Than
      bins bge  = {3'b101}; // Branch if Greater or Equal
      bins bltu = {3'b110}; // Branch if Less Than Unsigned
      bins bgeu = {3'b111}; // Branch if Greater or Equal Unsigned
    }


  // Cross with opcode is redundant (cp_funct3 already iff opcode==branch); removed for simplicity

  endgroup

  // Functional Coverage for U-Type Instructions (Upper Immediate)
  covergroup u_type_cg @(posedge testbench.clk);
    option.per_instance = 1;
    
    // Coverpoint for U-type opcodes
    cp_opcode: coverpoint testbench.uut.core_top.Instr[6:0] {
      bins lui   = {7'b0110111}; // Load Upper Immediate
      bins auipc = {7'b0010111}; // Add Upper Immediate to PC
    }


  endgroup

  // Functional Coverage for J-Type Instructions (Jump)
  covergroup j_type_cg @(posedge testbench.clk);
    option.per_instance = 1;
    
    // Coverpoint for J-type opcode
    cp_opcode: coverpoint testbench.uut.core_top.Instr[6:0] {
      bins jal = {7'b1101111}; // Jump and Link
    }
    

  endgroup

  // Constructor
  function new();
    r_type_cg = new();
    i_type_cg = new();
    s_type_cg = new();
    b_type_cg = new();
    u_type_cg = new();
    j_type_cg = new();
  endfunction

  // Method to print coverage report
  function void print_coverage_report();
    $display("=== Functional Coverage Report ===");
    $display("R-Type Functional Coverage: %f%%", r_type_cg.get_inst_coverage());
    $display("I-Type Functional Coverage: %f%%", i_type_cg.get_inst_coverage());
    $display("S-Type Functional Coverage: %f%%", s_type_cg.get_inst_coverage());
    $display("B-Type Functional Coverage: %f%%", b_type_cg.get_inst_coverage());
    $display("U-Type Functional Coverage: %f%%", u_type_cg.get_inst_coverage());
    $display("J-Type Functional Coverage: %f%%", j_type_cg.get_inst_coverage());
    $display("==================================");
  endfunction

endclass

