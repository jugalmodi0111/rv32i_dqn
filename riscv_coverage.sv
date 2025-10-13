// Global immediate value coverage
// This implementation tracks high positive, low positive, high negative, and low negative immediate values across all instruction types globally.

module riscv_coverage;
    // Declare coverage variables
    logic [31:0] high_positive;
    logic [31:0] low_positive;
    logic [31:0] high_negative;
    logic [31:0] low_negative;

    // Function to update coverage values
    function void update_coverage(logic [31:0] immediate);
        if (immediate > 0 && immediate < 2147483647) high_positive += 1;
        else if (immediate > 0) low_positive += 1;
        else if (immediate < 0 && immediate > -2147483648) high_negative += 1;
        else if (immediate < 0) low_negative += 1;
    endfunction

    // Add logic to call update_coverage based on instruction execution
endmodule