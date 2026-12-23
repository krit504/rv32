"""replay.py WITNESS.vcd VARIANT L [--prop PROP]: replay a formal witness on the CONCRETE RTL.
Reads the per-step input values of module `miter` from the sby trace, writes a Verilog testbench that drives the UNMODIFIED
rtl/mem_model.sv (model A) and the generated variant (model B, from make_variants.py) with exactly those inputs under the same
reset convention (reset in cycle 0), runs iverilog/vvp, and prints the first cycle where A and B differ on the observation
set of the property (FULL: ready+done+rdata@done, NOREADY: done+rdata@done, ACCEPT: dbg_accept).
Exit 0 if the replay diverges at the formal step (witness confirmed on RTL), 1 otherwise."""
import os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
INPUTS = ["i_valid", "i_addr", "d_valid", "d_we", "d_addr", "d_wdata", "d_be"]


def parse(path):
    ids, vals, t, scope = {}, {}, None, []
    for ln in open(path):
        ln = ln.strip()
        if ln.startswith("$scope"): scope.append(ln.split()[2])
        elif ln.startswith("$upscope"): scope.pop()
        elif ln.startswith("$var"):
            p = ln.split()
            if scope and scope[-1] == "miter" and p[4] in INPUTS + ["init"]: ids.setdefault(p[3], []).append(p[4])
        elif ln.startswith("#"): t = int(ln[1:]); vals.setdefault(t, {})
        elif ln and ln[0] in "01xz" and ln[1:] in ids:
            for n in ids[ln[1:]]: vals[t][n] = int(ln[0].replace("x", "0").replace("z", "0"))
        elif ln.startswith("b"):
            v, i = ln[1:].split()
            if i in ids:
                for n in ids[i]: vals[t][n] = int(v.replace("x", "0").replace("z", "0"), 2)
    return vals


def main():
    vcd, variant, L = sys.argv[1], sys.argv[2], int(sys.argv[3])
    prop = sys.argv[sys.argv.index("--prop") + 1] if "--prop" in sys.argv else "PROP_FULL"
    v = parse(vcd)
    times = sorted(v)
    steps, cur = [], {}
    for t in times:                              # carry values forward: VCD stores changes only; sby writes 2 timestamps per step (clk 0, clk 1)
        cur.update(v[t])
        if t % 10 == 0: steps.append(dict(cur))
    w = tempfile.mkdtemp(prefix="replay_", dir=os.environ.get("REPLAY_ROOT", "/tmp"))
    subprocess.run([sys.executable, os.path.join(HERE, "make_variants.py"), os.path.join(w, "src")], check=True, capture_output=True)
    n = len(steps)
    LB = 16
    ini = "".join(f"        ivs[{k}]={s.get('i_valid',0)}; ia[{k}]={s.get('i_addr',0)}; dvs[{k}]={s.get('d_valid',0)}; dwe[{k}]={s.get('d_we',0)}; da[{k}]={s.get('d_addr',0)}; dw[{k}]={8*LB}'h{s.get('d_wdata',0):x}; dbe[{k}]={s.get('d_be',0)};\n" for k, s in enumerate(steps))
    tb = f"""`timescale 1ns/1ps
module rt;
  localparam N={n}, L={L}, LB={LB}, W=8;
  reg clk=0; integer k=0; reg rst_n=0;
  reg ivs[0:N-1]; reg [31:0] ia[0:N-1]; reg dvs[0:N-1]; reg dwe[0:N-1]; reg [31:0] da[0:N-1]; reg [8*LB-1:0] dw[0:N-1]; reg [LB-1:0] dbe[0:N-1];
  initial begin
{ini}  end
  wire iv = (k==0) ? 1'b0 : ivs[k], dv = (k==0) ? 1'b0 : dvs[k];
  wire ddr_b, dbd;
  wire ar,ad,br,bd,adr,ddr,aa,bb; wire [8*LB-1:0] ard,drd,brd,dbrd;
  mem_model #(.WORDS(W),.LINE_BYTES(LB),.LATENCY(L)) A(.clk(clk),.rst_n(rst_n),.i_valid(iv),.i_ready(ar),.i_addr(ia[k]),.i_done(ad),.i_rdata(ard),
     .d_valid(dv),.d_ready(adr),.d_we(dwe[k]),.d_addr(da[k]),.d_wdata(dw[k]),.d_be(dbe[k]),.d_done(ddr),.d_rdata(drd));
  mem_model_b #(.WORDS(W),.LINE_BYTES(LB),.LATENCY(L)) B(.clk(clk),.rst_n(rst_n),.i_valid(iv),.i_ready(br),.i_addr(ia[k]),.i_done(bd),.i_rdata(brd),
     .d_valid(dv),.d_ready(ddr_b),.d_we(dwe[k]),.d_addr(da[k]),.d_wdata(dw[k]),.d_be(dbe[k]),.d_done(dbd),.d_rdata(dbrd),.dbg_accept(bb));
  assign aa = (A.state == 1'b0) && (A.take_d || A.take_i);
  integer first=-1, bacc=-1, bdone=-1;
  always @(negedge clk) begin
    // observation sampled before the edge that ends cycle k
    if (k>0 && bacc<0 && ((iv&&br)||(dv&&ddr_b))) bacc=k;
    if (k>0 && bdone<0 && (bd||dbd)) bdone=k;
    if (k>0) begin
      case ("{prop}")
        "PROP_FULL":    if (first<0 && (ar!==br || adr!==ddr_b || ad!==bd || ddr!==dbd || (ad && ard!==brd) || (ddr && drd!==dbrd))) first=k;
        "PROP_NOREADY": if (first<0 && (ad!==bd || ddr!==dbd || (ad && ard!==brd) || (ddr && drd!==dbrd))) first=k;
        "PROP_ACCEPT":  if (first<0 && aa!==bb) first=k;
      endcase
    end
  end
  always #5 clk=~clk;
  always @(posedge clk) begin if (k==0) rst_n<=1; if (k==N-1) begin $display("REPLAY first_divergence_step=%0d of %0d B_first_accept_step=%0d B_first_done_step=%0d B_accept_to_done=%0d (documented L=%0d)", first, N, bacc, bdone, bdone-bacc, L); $finish; end k<=k+1; end
endmodule
"""
    open(os.path.join(w, "rt.sv"), "w").write(tb)
    files = [os.path.join(HERE, "..", "..", "..", "rtl", "mem_model.sv"), os.path.join(w, "src", f"mem_model_b_{variant}.sv"), os.path.join(w, "rt.sv")]
    r = subprocess.run(["iverilog", "-g2012", "-o", os.path.join(w, "rt.vvp"), *files], capture_output=True, text=True)
    if r.returncode: print(r.stderr[:2000]); sys.exit(2)
    out = subprocess.run(["vvp", os.path.join(w, "rt.vvp")], capture_output=True, text=True, timeout=60).stdout
    print(out.strip())
    m = re.search(r"first_divergence_step=(-?\d+)", out)
    sys.exit(0 if m and int(m.group(1)) >= 0 else 1)


if __name__ == "__main__":
    main()
