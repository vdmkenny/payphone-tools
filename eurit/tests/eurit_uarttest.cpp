// license:BSD-3-Clause
// copyright-holders:vdmkenny
// test of the M37710 UARTs: UART0 and UART1 of one CPU connected to each other
#include "emu.h"
#include "cpu/m37710/m37710.h"
#include <bit>
#include <functional>
#include <vector>

namespace {
class t_state : public driver_device
{
public:
	t_state(const machine_config &c, device_type t, const char *tag) : driver_device(c, t, tag), m_cpu(*this, "maincpu") { }
	void t(machine_config &c);
protected:
	virtual void machine_start() override;
private:
	using fn = std::function<void()>;
	struct step { attotime wait; fn f; };
	void map(address_map &m) { m(0x8000, 0xffff).lr8(NAME([] (offs_t o) -> u8 { switch (o) { case 0: return 0x80; case 1: return 0xfe; case 0x7fff: return 0x80; default: return 0; } })); }
	required_device<m37702s1_device> m_cpu;
	emu_timer *m_t = nullptr, *m_x = nullptr;
	std::vector<step> m_s;
	size_t m_i = 0;
	std::vector<std::pair<attotime, int>> m_tx, m_clk, m_rts;
	int m_link = 1, m_extclk = 0;
	attotime m_mark;

	address_space &sp() { return m_cpu->space(AS_PROGRAM); }
	void w(int a, u8 d) { sp().write_byte(a, d); }
	void ww(int a, u16 d) { sp().write_word(a, d); }
	u8 r(int a) { return sp().read_byte(a); }
	u16 rw(int a) { return sp().read_word(a); }
	void ck(const char *n, bool ok, const std::string &s = "") { osd_printf_info("%s %s %s\n", ok ? "PASS" : "FAIL", n, s); }
	void eq(const std::string &n, int got, int want) { ck(n.c_str(), got == want, util::string_format("%x (%x)", got, want)); }
	void at(const std::string &n, attotime got, double bits) { double b = (got - m_mark).as_double() / m_bit; ck(n.c_str(), fabs(b - bits) < 0.01, util::string_format("%.3f (%.3f)", b, bits)); }
	double m_bit = 0;
	void add(double bits, fn f) { m_s.push_back({ attotime::from_double(bits * m_bit), f }); }
	void txd(int s) { m_tx.push_back({ machine().time(), s }); if (m_link) m_cpu->rxd_w<1>(s); }
	void clk(int s) { m_clk.push_back({ machine().time(), s }); if (m_link) m_cpu->clk_w<1>(s); }
	void rts1(int s) { m_rts.push_back({ machine().time(), s }); m_cpu->cts_w<0>(s); }
	void clear() { m_tx.clear(); m_clk.clear(); m_rts.clear(); m_mark = machine().time(); }
	void irqs_off() { for (int a = 0x71; a <= 0x74; a++) w(a, 0); }
	TIMER_CALLBACK_MEMBER(tick) { m_s[m_i].f(); if (++m_i < m_s.size()) m_t->adjust(m_s[m_i].wait); }
	TIMER_CALLBACK_MEMBER(xtick) { m_extclk ^= 1; m_cpu->clk_w<0>(m_extclk); m_cpu->clk_w<1>(m_extclk); }
	void script();
};

void t_state::machine_start()
{
	m_t = timer_alloc(FUNC(t_state::tick), this);
	m_x = timer_alloc(FUNC(t_state::xtick), this);
	script();
	m_t->adjust(attotime::from_msec(100));
}

void t_state::script()
{
	const int n = 0x33;
	m_bit = 16.0 * (n + 1) * 2 / 4096000; // 4.096 MHz, f2
	// setup: 0x05 = 8 bits, UART1 with RTS
	m_s.push_back({ attotime::zero, [=, this] { irqs_off(); for (int b : { 0x30, 0x38 }) { w(b, 0x05); w(b + 1, n); } w(0x34, 0x00); w(0x3c, 0x04);
		eq("ctrl0 reset", r(0x34) & 0x0f, 8); eq("ctrl1 reset", r(0x35), 2); eq("rts1 high", m_rts.empty() ? 1 : m_rts.back().second, 1); m_cpu->cts_w<0>(1); w(0x35, 1); ww(0x32, 0x53); clear(); } });
	add(5, [=, this] { eq("cts holds", m_tx.size(), 0); eq("tbuf full", r(0x35), 1); w(0x3d, 4); eq("rts1 low with RE", m_rts.back().second, 0); clear(); });
	add(0.9, [=, this] { eq("not started", m_tx.size(), 0); });
	add(0.2, [=, this] { eq("started", m_tx.size(), 1); at("start after one bit", m_tx[0].first, 1); eq("tbuf empty", r(0x35), 3); eq("tx reg full", r(0x34) & 8, 0); eq("tx irq", r(0x71) & 8, 8); at("rts high at start", m_rts[0].first, 1); eq("rts high", m_rts[0].second, 1); ww(0x32, 0xca); });
	add(9.3, [=, this] { eq("rx not complete", r(0x3d) & 8, 0); eq("tx reg full", r(0x34) & 8, 0); });  // 10.4
	add(0.2, [=, this] { eq("rx complete", r(0x3d), 0x0e); eq("tx reg empty", r(0x34) & 8, 8); eq("rx irq", r(0x74) & 8, 8); at("rts low at mid stop", m_rts[1].first, 10.5); eq("data", rw(0x3e), 0x53); eq("flags clear", r(0x3d), 6); });
	add(1.5, [=, this] { // 12.1: CTS was high when the stop bit started, low at 11
		eq("second running", r(0x34) & 8, 0); at("first stop", m_tx[m_tx.size() - 2].first, 10); at("second start", m_tx.back().first, 12); });
	add(10, [=, this] { eq("second data", rw(0x3e), 0x1ca); w(0x34, 4); clear(); ww(0x32, 0x53); });
	add(2, [=, this] { ww(0x32, 0xca); });
	add(9.1, [=, this] { at("continuous", m_tx.back().first, 11); r(0x3e); });
	add(10, [=, this] { eq("continuous data", rw(0x3e), 0x1ca); w(0x34, 0); eq("idle", r(0x34) & 8, 8); eq("txd idle", m_tx.back().second, 1); });
	// all formats
	for (int bits = 0; bits < 3; bits++) for (int par = 0; par < 3; par++) for (int stop = 0; stop < 2; stop++) for (int d : { 0x000, 0x1ff, 0x155, 0x0aa, 0x043 })
	{
		const int mode = 4 + bits + stop * 0x10 + (par == 1 ? 0x40 : par == 2 ? 0x60 : 0);
		add(3, [=, this] { w(0x30, mode); w(0x38, mode); });
		add(1, [=, this] { clear(); w(0x33, d >> 8); w(0x32, d); });
		const double len = 1 + 7 + bits + (par != 0) + 1 + stop;
		add(len + 0.4, [=, this] { eq("fmt early", r(0x3d) & 8, 0); });
		add(0.2, [=, this] { int m = (1 << (7 + bits)) - 1, e = d & m; if (BIT(e, 6 + bits)) e |= 0x1ff & ~m; eq("fmt flags", r(0x3d), 0x0e); eq(util::string_format("fmt %02x", mode), rw(0x3e), e);
			int ones = std::popcount(unsigned(d & m)), p = 1; for (auto &e : m_tx) if (e.first < m_mark + attotime::from_double((1 + 1 + 7 + bits + 0.5) * m_bit)) p = e.second; if (par) eq("parity bit", p, par == 1 ? !(ones & 1) : (ones & 1)); });
	}
	// errors
	add(3, [=, this] { w(0x30, 0x45); w(0x38, 0x65); w(0x74, 0); });
	add(3, [=, this] { ww(0x32, 0x41); });
	add(12, [=, this] { eq("parity error", r(0x3d), 0xce); eq("irq", r(0x74) & 8, 8); r(0x3f); eq("high read keeps", r(0x3d), 0xce); r(0x3e); eq("low read clears", r(0x3d), 6); w(0x30, 0x06); w(0x38, 0x05); ww(0x32, 0x0ff); });
	add(13, [=, this] { eq("framing error", r(0x3d), 0xae); w(0x3d, 0); eq("RE off clears", r(0x3d), 2); eq("rts high RE off", m_rts.back().second, 1); w(0x3d, 4); w(0x30, 0x05); ww(0x32, 0x11); });
	add(13, [=, this] { w(0x74, 0); ww(0x32, 0x22); });
	add(13, [=, this] { eq("overrun", r(0x3d), 0x9e); eq("no irq on overrun", r(0x74) & 8, 0); eq("newest data", rw(0x3e), 0x22); eq("cleared", r(0x3d), 6); w(0x38, 0x15); w(0x30, 0x05); w(0x34, 4); ww(0x32, 0x00); });
	add(3, [=, this] { ww(0x32, 0x00); });
	add(20, [=, this] { eq("2 stop bits missing", r(0x3d) & 0x20, 0x20); rw(0x3e); w(0x3d, 0); w(0x34, 0); });
	// sleep
	add(5, [=, this] { w(0x38, 0x85); w(0x3d, 4); w(0x74, 0); ww(0x32, 0x7f); });
	add(13, [=, this] { eq("asleep", r(0x3d), 6); eq("no irq", r(0x74) & 8, 0); eq("rts low", m_rts.back().second, 0); ww(0x32, 0x80); });
	add(13, [=, this] { eq("awake", r(0x3d), 0x0e); eq("data", rw(0x3e), 0x180); w(0x38, 0x05); ww(0x32, 0xa5); });
	// transmit disabled in mid character
	add(5, [=, this] { ww(0x32, 0x5a); w(0x35, 0); });
	add(20, [=, this] { eq("first sent", rw(0x3e) & 0xff, 0xa5); eq("second waits", r(0x35), 0); w(0x35, 1); });
	add(12, [=, this] { eq("second sent", rw(0x3e), 0x5a); m_link = 0; w(0x74, 0); m_cpu->rxd_w<1>(0); eq("rts high", m_rts.back().second, 1); });
	add(0.3, [=, this] { m_cpu->rxd_w<1>(1); });
	add(0.4, [=, this] { eq("false start", m_rts.back().second, 0); });
	add(12, [=, this] { eq("nothing received", r(0x3d), 6); m_cpu->rxd_w<1>(0); });
	add(40, [=, this] { eq("break once", r(0x3d), 0xae); eq("break data", rw(0x3e), 0); m_cpu->rxd_w<1>(1); m_link = 1; });
	// clock stops in mid character
	add(5, [=, this] { clear(); ww(0x32, 0x3c); });
	add(4, [=, this] { m_cpu->set_unscaled_clock(0); });
	add(40, [=, this] { eq("stopped", r(0x3d), 6); m_cpu->set_unscaled_clock(4096000); });
	add(14, [=, this] { eq("resumed", r(0x3d), 0x0e); eq("data", rw(0x3e), 0x3c); });
	// external clock: 16 per bit with divider 1
	add(5, [=, this] { w(0x30, 0x0d); w(0x38, 0x0d); w(0x31, 0); w(0x39, 0); m_x->adjust(attotime::zero, 0, attotime::from_double(m_bit / 32)); });
	add(5, [=, this] { clear(); ww(0x32, 0x96); });
	add(10.3, [=, this] { eq("ext early", r(0x3d) & 8, 0); });
	add(0.4, [=, this] { eq("ext data", rw(0x3e), 0x196); m_x->adjust(attotime::never); m_extclk = 1; m_cpu->clk_w<0>(1); m_cpu->clk_w<1>(1); w(0x30, 0); w(0x38, 0); w(0x35, 0); w(0x3d, 0); });
	// synchronous, internal to external
	add(3, [=, this] { w(0x31, n); w(0x30, 0x01); w(0x38, 0x09); w(0x3d, 5); w(0x35, 5); w(0x74, 0); w(0x73, 0); ww(0x3a, 0x35); eq("sync rts low", m_rts.back().second, 0); clear(); ww(0x32, 0xb1); });
	add(2, [=, this] { const double sb = m_bit / 8; eq("clk edges", m_clk.size(), 16); m_bit = sb; at("first clk", m_clk[0].first, 1); at("clk high", m_clk[1].first, 1.5); at("last edge", m_clk[15].first, 8.5); at("rts high", m_rts[0].first, 1); at("rts low", m_rts[1].first, 8.5); m_bit = sb * 8;
		eq("sync data", rw(0x3e), 0x1b1); eq("slave tx", r(0x3d), 7); eq("irq rx", r(0x74) & 8, 8); eq("irq tx", r(0x73) & 8, 8); eq("sync master", r(0x35) & 0xfa, 0x0a); eq("empty", r(0x34) & 8, 8); ww(0x3a, 0x35); clear(); ww(0x32, 0x12); ww(0x32, 0x34); });
	add(2, [=, this] { eq("overwritten", m_clk.size(), 16); eq("sync again", rw(0x3e), 0x34); ww(0x3a, 0x35); w(0x34, 4); clear(); ww(0x32, 0x77); });
	add(0.2, [=, this] { ww(0x32, 0x81); ww(0x3a, 0x55); });
	add(0.2, [] { });
	add(3, [=, this] { const double sb = m_bit / 8; eq("clk edges continuous", m_clk.size(), 32); m_bit = sb; at("9th clock", m_clk[16].first, 9); m_bit = sb * 8; eq("overrun in sync", r(0x3d) & 0xf8, 0x18); eq("last", rw(0x3e), 0x181);
		w(0x14, 0xff); w(0x12, 0xff); osd_printf_info("DONE\n"); });
}

void t_state::t(machine_config &c)
{
	M37702S1(c, m_cpu, 4096000);
	m_cpu->set_addrmap(AS_PROGRAM, &t_state::map);
	m_cpu->txd0_cb().set([this] (int s) { txd(s); });
	m_cpu->clk0_cb().set([this] (int s) { clk(s); });
	m_cpu->rts1_cb().set([this] (int s) { rts1(s); });
	m_cpu->p8_out_cb().set([this] (offs_t, u8 d, u8 m) { eq("p8 mask", m, 0x64); });
	m_cpu->txd1_cb().set([this] (int s) { if (m_link) m_cpu->rxd_w<0>(s); });
}
ROM_START( dsctest ) ROM_END
ROM_START( eurit30 ) ROM_END
}
SYST( 1990, dsctest, 0, 0, t, 0, t_state, empty_init, "t", "t", MACHINE_NO_SOUND_HW )
SYST( 1990, eurit30, 0, 0, t, 0, t_state, empty_init, "t", "t", MACHINE_NO_SOUND_HW )
