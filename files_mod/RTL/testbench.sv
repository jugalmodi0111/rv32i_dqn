`timescale 1ns / 1ps

// Include the coverage file
`include "riscv_coverage.sv"

module testbench;

  // Inputs
  reg clk;
  reg reset;

  // Outputs
  wire [31:0] WriteData;
  wire [31:0] DataAddr;
  wire MemWrite;

  // Coverage instance
  riscv_coverage coverage_inst;

  // Instantiate the Unit Under Test (UUT)
  Single_Cycle_Top uut (
    .clk(clk),
    .reset(reset),
    .WriteData(WriteData),
    .DataAddr(DataAddr),
    .MemWrite(MemWrite)
  );

  // Clock generation
  initial begin
    clk = 0;
    forever #5 clk = ~clk;
  end

  // Test sequence
  initial begin
    // Create coverage instance
    coverage_inst = new();

    // Initialize Inputs
    reset = 1;
    #20;
    reset = 0;

    // Wait for a few cycles to see the output
    #200;

    // Monitor the outputs
    $monitor("Time=%0t, PC=%h, Instr=%h, WriteData=%h, DataAddr=%h, MemWrite=%b", $time, uut.PC, uut.core_top.Instr, WriteData, DataAddr, MemWrite);
    
    #5000; // Extended simulation time to cover more instructions

    // Report coverage for all instruction types
    coverage_inst.print_coverage_report();

    // Finish simulation
    $finish;
  end

endmodule

