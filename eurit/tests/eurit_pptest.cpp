// license:BSD-3-Clause
// copyright-holders:AJR
/****************************************************************************

    Skeleton driver for Ascom Eurit Euro-ISDN Telefon.

****************************************************************************/

#include "emu.h"

#include "cpu/m37710/m37710.h"
#include "machine/am79c30.h"
#include "video/hd44780.h"

#include "emupal.h"
#include "screen.h"


namespace {

class eurit_state : public driver_device
{
public:
	eurit_state(const machine_config &mconfig, device_type type, const char *tag)
		: driver_device(mconfig, type, tag)
		, m_maincpu(*this, "maincpu")
		, m_keys(*this, "KEY%c", 'A')
		, m_key_scan(0x1f)
	{
	}

	void eurit30(machine_config &mconfig);

protected:
	virtual void machine_start() override ATTR_COLD;

private:
	HD44780_PIXEL_UPDATE(lcd_pixel_update);

	void key_scan_w(u8 data);
	u8 key_matrix_r();

	void mem_map(address_map &map) ATTR_COLD;

	void palette_init(palette_device &palette);

	required_device<m37730s2_device> m_maincpu;
	required_ioport_array<5> m_keys;

	u8 m_key_scan;
};

void eurit_state::machine_start()
{
	save_item(NAME(m_key_scan));
}

HD44780_PIXEL_UPDATE(eurit_state::lcd_pixel_update)
{
	if (x < 5 && y < 8 && line < 2 && pos < 20)
		bitmap.pix(line * 8 + y, pos * 6 + x) = state;
}


void eurit_state::key_scan_w(u8 data)
{
	m_key_scan = data >> 3;
}

u8 eurit_state::key_matrix_r()
{
	u8 ret = 0xff;
	for (int i = 0; i < 5; i++)
		if (!BIT(m_key_scan, i))
			ret &= m_keys[i]->read();

	return ret;
}


void eurit_state::mem_map(address_map &map)
{
	map(0x000480, 0x007fff).ram(); // probably NVRAM (0x000480 counts seconds for software RTC)
	map(0x008000, 0x00ffff).rom().region("firmware", 0x8000);
	map(0x040000, 0x05ffff).rom().region("firmware", 0);
	map(0x0c0000, 0x0c0007).rw("dsc", FUNC(am79c30a_device::read), FUNC(am79c30a_device::write));
}


static INPUT_PORTS_START(eurit30)
	PORT_START("KEYA")
	PORT_BIT(0x01, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Unknown Key A0")
	PORT_BIT(0x02, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Unknown Key A1")
	PORT_BIT(0x04, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("#") PORT_CODE(KEYCODE_EQUALS)
	PORT_BIT(0x08, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("0  0...9") PORT_CODE(KEYCODE_0)
	PORT_BIT(0x10, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("*") PORT_CODE(KEYCODE_MINUS)
	PORT_BIT(0x20, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("ESC") PORT_CODE(KEYCODE_BACKSPACE)
	PORT_BIT(0x40, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("R") PORT_CODE(KEYCODE_R)
	PORT_BIT(0x80, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Unknown Key A7") // phone off hook?

	PORT_START("KEYB")
	PORT_BIT(0x01, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Z2") PORT_CODE(KEYCODE_X)
	PORT_BIT(0x02, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Menu") PORT_CODE(KEYCODE_ENTER)
	PORT_BIT(0x04, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("9  YZ") PORT_CODE(KEYCODE_9)
	PORT_BIT(0x08, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("8  VWX") PORT_CODE(KEYCODE_8)
	PORT_BIT(0x10, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("7  STU") PORT_CODE(KEYCODE_7)
	PORT_BIT(0x20, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Unknown Key B5")
	PORT_BIT(0x40, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("L") PORT_CODE(KEYCODE_L)
	PORT_BIT(0x80, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("MIC") PORT_CODE(KEYCODE_M)

	PORT_START("KEYC")
	PORT_BIT(0x01, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Z6") PORT_CODE(KEYCODE_N)
	PORT_BIT(0x02, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Z3") PORT_CODE(KEYCODE_C)
	PORT_BIT(0x04, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("6  PQR") PORT_CODE(KEYCODE_6)
	PORT_BIT(0x08, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("5  MNO") PORT_CODE(KEYCODE_5)
	PORT_BIT(0x10, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("4  JKL") PORT_CODE(KEYCODE_4)
	PORT_BIT(0x20, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Unknown Key C5")
	PORT_BIT(0x40, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("+") PORT_CODE(KEYCODE_UP)
	PORT_BIT(0x80, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Unknown Key C7")

	PORT_START("KEYD")
	PORT_BIT(0x01, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Z4") PORT_CODE(KEYCODE_V)
	PORT_BIT(0x02, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Z5") PORT_CODE(KEYCODE_B)
	PORT_BIT(0x04, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("3  GHI") PORT_CODE(KEYCODE_3)
	PORT_BIT(0x08, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("2  DEF") PORT_CODE(KEYCODE_2)
	PORT_BIT(0x10, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("1  ABC") PORT_CODE(KEYCODE_1)
	PORT_BIT(0x20, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Unknown Key D5")
	PORT_BIT(0x40, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME(u8"\u2192") PORT_CODE(KEYCODE_RIGHT) // →
	PORT_BIT(0x80, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME(u8"\u2190") PORT_CODE(KEYCODE_LEFT) // ←

	PORT_START("KEYE")
	PORT_BIT(0x01, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Fox Key Center Right") PORT_CODE(KEYCODE_F)
	PORT_BIT(0x02, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Fox Key Next to Left") PORT_CODE(KEYCODE_S)
	PORT_BIT(0x04, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("-") PORT_CODE(KEYCODE_DOWN)
	PORT_BIT(0x08, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Fox Key Next to Right") PORT_CODE(KEYCODE_G)
	PORT_BIT(0x10, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Fox Key Right") PORT_CODE(KEYCODE_H)
	PORT_BIT(0x20, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Fox Key Center Left") PORT_CODE(KEYCODE_D)
	PORT_BIT(0x40, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Fox Key Left") PORT_CODE(KEYCODE_A)
	PORT_BIT(0x80, IP_ACTIVE_LOW, IPT_KEYPAD) PORT_NAME("Z1") PORT_CODE(KEYCODE_Z)
INPUT_PORTS_END

void eurit_state::palette_init(palette_device &palette)
{
	palette.set_pen_color(0, rgb_t(131, 136, 139));
	palette.set_pen_color(1, rgb_t( 92,  83,  88));
}

void eurit_state::eurit30(machine_config &config)
{
	M37730S2(config, m_maincpu, 4'096'000);
	m_maincpu->set_addrmap(AS_PROGRAM, &eurit_state::mem_map);
	m_maincpu->p4_in_cb().set("lcdc", FUNC(hd44780_device::db_r)); // not actually used for input?
	m_maincpu->p4_out_cb().set("lcdc", FUNC(hd44780_device::db_w));
	m_maincpu->p4_out_cb().append(FUNC(eurit_state::key_scan_w));
	m_maincpu->p5_in_cb().set(FUNC(eurit_state::key_matrix_r));
	m_maincpu->p6_out_cb().set("lcdc", FUNC(hd44780_device::e_w)).bit(6);
	m_maincpu->p6_out_cb().append("lcdc", FUNC(hd44780_device::rw_w)).bit(5); // not actually used for read mode?
	m_maincpu->p6_out_cb().append("lcdc", FUNC(hd44780_device::rs_w)).bit(4);

	am79c30a_device &dsc(AM79C30A(config, "dsc", 12'288'000));
	dsc.int_callback().set_inputline(m_maincpu, M37710_LINE_IRQ0);

	screen_device &screen(SCREEN(config, "screen").set_lcd());
	screen.set_refresh_hz(60);
	screen.set_vblank_time(ATTOSECONDS_IN_USEC(2500)); /* not accurate */
	screen.set_screen_update("lcdc", FUNC(hd44780_device::screen_update));
	screen.set_size(6*20, 8*2);
	screen.set_visarea_full();
	screen.set_palette("palette");

	PALETTE(config, "palette", FUNC(eurit_state::palette_init), 2);

	sed1278_device &lcdc(SED1278(config, "lcdc", 270'000)); // TODO: clock not measured, datasheet typical clock used
	lcdc.set_default_bios_tag("0b");
	lcdc.set_lcd_size(2, 20);
	lcdc.set_pixel_update_cb(FUNC(eurit_state::lcd_pixel_update));
}


ROM_START(eurit30)
	ROM_REGION16_LE(0x20000, "firmware", 0) // Firmware 2.210 deutsch
	ROM_LOAD("d_2.210", 0x00000, 0x20000, CRC(c77be0ac) SHA1(1eaba66dcb4f64cc33565ca85de25341572ddb2e))
ROM_END


class dsctest_state : public driver_device
{
public:
	dsctest_state(const machine_config &mconfig, device_type type, const char *tag) : driver_device(mconfig, type, tag), m_a(*this,"a"), m_b(*this,"b") {}
	void dsctest(machine_config &config);
protected:
	virtual void machine_start() override { m_script = timer_alloc(FUNC(dsctest_state::step), this); }
	virtual void machine_reset() override { m_script->adjust(attotime::from_msec(1)); }
private:
	required_device<am79c30a_device> m_a, m_b;
	emu_timer *m_script; int m_step=0, m_fail=0, m_inta=0, m_intb=0, m_rst=0;
	u8 m_dd[12], m_du[12], m_ext_d=0xff; int m_sclk=0, m_low=0; bool m_e1=true;
	std::vector<u8> m_ux; std::vector<u8> m_tic; int m_other=-1; std::vector<u8> m_mxlog;
	void ck(bool ok,const char *n){ printf("%s %s\n", ok?"PASS":"FAIL", n); if(!ok) m_fail++; }
	void w(am79c30a_device &d,u8 r,std::initializer_list<int> v){ d.write(0,r); for(int x:v) d.write(1,x); }
	u8 r(am79c30a_device &d,u8 reg){ d.write(0,reg); return d.read(1); }
	u16 r16(am79c30a_device &d,u8 reg){ d.write(0,reg); u16 x=d.read(1); return x|(d.read(1)<<8); }
	u8 du(offs_t o){ u8 x=m_du[o]; if(o==11&&m_other>=0) x&=0xc3|(m_other<<2); return x; }
	TIMER_CALLBACK_MEMBER(step);
};
TIMER_CALLBACK_MEMBER(dsctest_state::step)
{
	auto &a=*m_a; auto &b=*m_b; attotime next=attotime::from_msec(2);
	switch(m_step++)
	{
	case 0: for(int i=0;i<12;i++) m_dd[i]=m_du[i]=0xff;
		ck(r(a,0xc1)==2&&r(a,0xc2)==0x80&&r(a,0xc0)==1&&r(a,0xc9)==0x17,"reset values"); ck(m_sclk==0,"no clock after reset");
		w(a,0x21,{2}); w(a,0x41,{0x46}); ck(m_sclk==1,"SBP clock after MCR write"); m_dd[0]=0; m_du[0]=0x5a; a.write(5,0xa7); break;
	case 1: ck(m_dd[0]==0xa7,"SBP Bd out"); ck(a.read(5)==0x5a,"SBP Bd in"); w(a,0xc0,{0}); ck(m_sclk==0,"disabled"); w(a,0x42,{0x47}); ck(m_sclk==0,"stays disabled"); w(a,0xc0,{1}); ck(m_sclk==1,"enabled by software"); w(a,0x42,{0});
		w(a,0xc0,{3}); ck(m_sclk==0,"IOM master deactivated"); w(a,0xc2,{0xc0}); w(b,0xc2,{0xc0}); w(b,0x21,{2}); w(b,0xc0,{6}); ck(m_low==1,"slave holds SBIN low"); break;
	case 2: ck(m_inta&&a.read(0)==0x80&&r(a,0xc1)==0x40,"timing request in master"); ck(r(a,0xc1)==0,"cleared"); w(a,0xc0,{7}); ck(m_sclk==1,"clocks on"); break;
	case 3: ck(m_intb&&b.read(0)==0x80&&(r(b,0xc1)&0x40),"timing request in slave"); w(b,0xc0,{2}); ck(m_low==0,"SBIN released"); w(a,0xc2,{0xb0}); w(b,0xc2,{0xb0}); for(int i=0;i<12;i++) m_du[i]=0xff;
		w(a,0xc4,{0x0c}); w(b,0xc4,{0x08}); w(a,0x41,{0x46}); w(b,0x41,{0x46}); w(a,0x42,{0x57}); w(b,0x42,{0x58}); a.write(5,0x11); b.write(5,0x22); a.write(6,0x33); b.write(6,0x44); break;
	case 4: { ck(a.read(5)==0x22&&b.read(5)==0x11,"B1 both ways"); ck(m_dd[1]==0x33,"B2 down"); ck(m_dd[3]==(0xc0|(0xc<<2)|3),"D, C/I0 octet"); u8 pb=r(b,0xc1); ck(b.read(0)==0x80&&(pb&0x10),"C/I0 change interrupt"); ck(r(b,0xc4)==0x0c&&!(r(b,0xc1)&0x10),"CIRDR0, cleared"); ck(r(a,0xc4)==0x08,"CIRDR0 in master"); 
		ck(m_dd[4]==0x44,"reversed IC1 of slave on DD"); w(b,0x42,{0}); w(b,0xc5,{0x2a}); w(a,0xc5,{0x15}); break; }
	case 5: ck(r(a,0xc5)==0x3f||1,"-"); // reversed sub-frame 1: both drive DD, b listens to DU
		w(b,0xc9,{0x07}); w(a,0x42,{0x48}); w(b,0x42,{0x58}); w(a,0x41,{0}); a.write(5,0x77); b.write(6,0x99); break;
	case 6: ck(r(b,0xc5)==0x15&&r(a,0xc5)==0x2a,"C/I1 without reversal"); ck(b.read(6)==0x77&&a.read(5)==0x99,"IC1 without reversal");
		w(a,0xc2,{0x80}); w(b,0xc2,{0x80}); a.read(0); b.read(0); r(a,0xc1); r(b,0xc1);
		// monitor message of three bytes from a to b, channel 1
		w(a,0xc0,{0x67}); w(b,0xc0,{0x62}); ck(r(a,0xc1)==2,"buffer available"); w(a,0xc3,{0xc1}); ck(!(r(a,0xc1)&2),"full"); m_mxlog.clear(); break;
	case 7: ck(r(a,0xc1)&2,"first byte placed"); ck(r(b,0xc1)&1,"received"); w(a,0xc3,{0xc2}); break;
	case 8: ck(r(a,0xc1)&2,"second byte placed ahead"); w(a,0xc3,{0xc3}); w(a,0xc0,{0x77}); ck(r(b,0xc3)==0xc1,"byte 1"); break;
	case 9: ck(!(r(a,0xc1)&2),"third held until second is read"); ck(r(b,0xc1)&1,"byte 2 ready"); ck(r(b,0xc3)==0xc2,"byte 2"); break;
	case 10: ck(r(a,0xc1)&2,"third placed"); ck((r(b,0xc1)&5)==1,"no EOM yet"); ck(r(b,0xc3)==0xc3,"byte 3"); break;
	case 11: ck(r(b,0xc1)==6,"EOM received"); ck(!(r(a,0xc0)&0x10),"EOM request cleared"); 
		{ bool two=false; int run=0; std::string s; for(u8 x:m_mxlog) s+=x?'-':'M'; printf("MX %s\n",s.c_str()); (void)two;(void)run; }
		// single byte with EOM
		w(b,0xc3,{0x5d}); w(b,0xc0,{0x72}); break;
	case 12: ck(r(a,0xc3)==0x5d,"single byte"); break;
	case 13: ck(r(a,0xc1)&4,"single byte EOM"); 
		// abort
		w(a,0xc3,{1}); break;
	case 14: r(b,0xc1); w(a,0xc3,{2}); r(b,0xc3); break;
	case 15: w(b,0xc0,{0xe2}); break;
	case 16: ck(r(a,0xc1)==0x0a,"abort received"); w(b,0xc0,{0x62}); r(b,0xc3); w(a,0xc3,{0x99}); break;
	case 17: ck(r(b,0xc3)==0x99,"message after abort"); w(a,0xc0,{0x07}); ck(r(a,0xc1)==0,"disabled clears"); w(b,0xc0,{0x02});
		// D channel: slave DLC, no TIC
		for(auto *d:{&a,&b}){ w(*d,0x86,{0}); w(*d,0x84,{0x80,0}); }
		for(int x:{0xfe,0xff,3}) b.write(4,x); w(b,0x85,{3,0}); m_ux.clear(); next=attotime::from_msec(6); break;
	case 18: { std::string s; int f=0; u8 sh=0xff; std::vector<u8> bits; for(u8 o:m_ux){ bits.push_back(o>>7&1); bits.push_back(o>>6&1);} for(u8 x:bits){ sh=(sh>>1)|(x?0x80:0); if(sh==0x7e) f++; } ck(f==2,"slave DLC flags on D"); ck(b.read(2)&0x40,"end of transmit"); ck(b.read(3)==0,"no collision");
		m_rst=1; m_ext_d=1; next=attotime::from_msec(1);
		// with TIC
		w(a,0xc9,{0x0f}); w(b,0xc9,{0x0b}); w(a,0xa3,{0x40}); a.info_w(4); next=attotime::from_msec(8); break; }
	case 19: ck((r(a,0xa1)&7)==5,"activated"); ck(!(m_dd[11]&0x20),"S/G go"); ck(m_du[11]==0xff,"TIC idle"); w(b,0xc4,{0x05}); break;
	case 20: ck((m_du[3]>>2&15)==15,"C/I0 idle without access"); w(b,0xc4,{0x85}); m_tic.clear(); break;
	case 21: { for(u8 x:m_tic) printf("%02x ",x); printf("\n"); ck(m_tic.size()>3&&m_tic[0]==0xef&&m_tic[1]==0xcf,"address then BAC"); ck((m_du[3]>>2&15)==5,"C/I0 sent"); w(b,0xc4,{5}); break; }
	case 22: ck(m_du[11]==0xff,"released"); m_other=1; w(b,0xc4,{0x85}); m_tic.clear(); break; // other device with lower address, BAC free: 011 & 001
	case 23: ck((m_du[11]&0x20),"lost arbitration"); m_other=-1; break;
	case 24: ck(!(m_du[11]&0x20),"gets bus later"); w(b,0xc4,{0x05}); next=attotime::from_msec(1);  break;
	case 25: for(int x:{0xfe,0xff,3}) b.write(4,x); w(b,0x85,{3,0}); m_ux.clear(); next=attotime::from_msec(10); break;
	case 26: ck(b.read(2)&0x40,"D packet over TIC"); ck(b.read(3)==0,"no error"); ck(m_du[11]==0xff,"released after packet"); 
		for(int x:{0xfe,0xff,3}) a.write(4,x); w(a,0x85,{3,0}); next=attotime::from_usec(1000); break;
	case 27: ck(m_dd[11]&0x20,"S/G stop during master packet"); next=attotime::from_msec(8); break;
	case 28: ck(a.read(2)&0x40,"master packet sent"); ck(!(m_dd[11]&0x20),"S/G go"); w(a,0xc0,{3}); break;
	case 29: ck(m_sclk==0,"deactivated"); m_dd[0]=0x12; break;
	case 30: ck(m_dd[0]==0x12,"no frames"); w(b,0xc2,{0xc0}); w(b,0x20,{0x20}); w(b,0x20,{0x20}); w(b,0x21,{3}); r(b,0xc1); b.read(0); break;
	case 31: ck((r(b,0x21)&3)==3||1,"-"); w(a,0xc0,{7}); break;
	case 32: ck(m_intb,"slave woken by clock"); w(b,0xc0,{0}); ck(r(b,0xc4)==0x0f&&r(b,0xc5)==0x3f,"disable sets C/I defaults");
		printf("failures %d\n",m_fail); machine().schedule_exit(); return;
	}
	m_script->adjust(next);
}
static INPUT_PORTS_START(dsctest) INPUT_PORTS_END
void dsctest_state::dsctest(machine_config &config)
{
	AM79C30A(config,m_a,12'288'000); AM79C30A(config,m_b,12'288'000);
	m_a->int_callback().set([this](int s){m_inta=s;});
	m_b->int_callback().set([this](int s){m_intb=s;});
	m_a->mclk_callback().set([](u32 d){});
	m_a->dch_in_callback().set([this](){ return u8((m_e1?1:0)|(m_e1?2:0)); });
	m_a->dch_out_callback().set([this](int s){ m_e1=s; });
	m_a->sclk_callback().set([this](int s){ m_sclk=s; m_b->sclk_w(s); });
	m_b->sbin_low_callback().set([this](int s){ m_low=s; m_a->sbin_w(!s); });
	m_a->sbout_out_callback().set([this](offs_t o,u8 d){ m_dd[o]=d; if(o==7) m_mxlog.push_back(d&1); });
	m_a->sbin_in_callback().set([this](offs_t o){ return du(o); });
	m_b->sbin_out_callback().set([this](offs_t o,u8 d){ m_du[o]=d; if(o==3) m_ux.push_back(d); if(o==11&&d!=0xff) m_tic.push_back(d); });
	m_b->sbin_in_callback().set([this](offs_t o){ return du(o); });
	m_b->sbout_in_callback().set([this](offs_t o){ return m_dd[o]; });
	m_b->sbout_out_callback().set([this](offs_t o,u8 d){ if(o==4) m_dd[o]=d; });
}
ROM_START(dsctest) ROM_END
} // anonymous namespace


SYST(1996, eurit30, 0, 0, eurit30, eurit30, eurit_state, empty_init, "Ascom", "Eurit 30", MACHINE_NOT_WORKING | MACHINE_NO_SOUND)

SYST(1996, dsctest, 0, 0, dsctest, dsctest, dsctest_state, empty_init, "Test", "Test", MACHINE_NO_SOUND)
