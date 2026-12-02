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
	virtual void machine_start() override { m_script = timer_alloc(FUNC(dsctest_state::step), this); m_co=1; }
	virtual void machine_reset() override { m_script->adjust(attotime::from_msec(1)); }
private:
	required_device<am79c30a_device> m_a, m_b;
	emu_timer *m_script; int m_step=0, m_co=1; int m_fail=0;
	int m_da=1,m_db=1,m_force=-1; int m_inta=0; u8 m_info[2]={0,0}; u32 m_mclk=0;
	std::vector<u8> m_nt; size_t m_ntpos=0; // bits to TE
	std::vector<u8> m_up; // bits from TEs
	u8 in() { return 0; }
	// E is the wired AND of the bits last sent
	u8 ina() { u8 d=(m_ntpos<m_nt.size())?m_nt[m_ntpos++]:1; m_lastd=d; return d|((m_force>=0?m_force:(m_da&m_db))<<1); }
	u8 inb() { return m_lastd|((m_force>=0?m_force:(m_da0&m_db))<<1); }
	u8 m_lastd=1; int m_da0=1;
	void outa(int s) { m_na=s; m_da_p=s; m_pend=1; m_up.push_back(s); m_da0=m_da; m_da=s; }
	void outb(int s) { m_db=s; }
	int m_na=1,m_da_p=1,m_pend=0;
	void ck(bool ok,const char *n){ printf("%s %s\n", ok?"PASS":"FAIL", n); if(!ok) m_fail++; }
	void w(am79c30a_device &d,u8 r,std::initializer_list<int> v){ d.write(0,r); for(int x:v) d.write(1,x); }
	u8 r(am79c30a_device &d,u8 reg){ d.write(0,reg); return d.read(1); }
	u16 r16(am79c30a_device &d,u8 reg){ d.write(0,reg); u16 x=d.read(1); return x|(d.read(1)<<8); }
	static u16 fcs(const std::vector<u8>&p){ u16 c=0xffff; for(u8 b:p) for(int i=0;i<8;i++){ bool x=((c&1)!=((b>>i)&1)); c>>=1; if(x)c^=0x8408; } return ~c; }
	void flag(std::vector<u8>&o){ for(int i=0;i<8;i++) o.push_back((0x7e>>i)&1); }
	std::vector<u8> frame(std::vector<u8> p,bool bad=false,int extra=0){ u16 f=fcs(p); if(bad)f^=1; p.push_back(f&0xff); p.push_back(f>>8); std::vector<u8> o; flag(o); int ones=0; auto put=[&](int b){o.push_back(b); ones=b?ones+1:0; if(ones==5){o.push_back(0);ones=0;}}; for(u8 b:p) for(int i=0;i<8;i++) put((b>>i)&1); for(int i=0;i<extra;i++) put(0); flag(o); return o; }
	void nt(std::vector<u8> b){ m_nt=std::move(b); m_ntpos=0; }
	// independent decoder of bits from the TE
	std::vector<std::vector<u8>> decode(){ std::vector<std::vector<u8>> res; std::vector<u8> bits; int ones=0; bool inf=false; for(u8 b:m_up){ if(b){ ones++; if(ones>=7){inf=false;bits.clear();} else if(inf) bits.push_back(1);} else { if(ones==6){ if(inf&&bits.size()>=7+16){ bits.resize(bits.size()-7+0); while(bits.size()%8) bits.pop_back(); std::vector<u8> p; for(size_t i=0;i<bits.size();i+=8){u8 x=0; for(int k=0;k<8;k++) x|=bits[i+k]<<k; p.push_back(x);} res.push_back(p);} inf=true; bits.clear(); } else if(ones==5){} else if(inf) bits.push_back(0); ones=0; } } return res; }
	TIMER_CALLBACK_MEMBER(step);
};
TIMER_CALLBACK_MEMBER(dsctest_state::step)
{
	auto &a=*m_a; auto &b=*m_b; attotime next=attotime::from_msec(5);
	static std::vector<u8> big;
	switch(m_step++)
	{
	case 0:
		ck(a.read(7)==0x10,"DSR2 reset 10"); ck(r(a,0x8e)==3,"DMR3 reset 03"); ck(r(a,0x8c)==0xfe&&r(a,0x8d)==0xff,"FRAR4/SRAR4"); ck(r(a,0xa1)==0,"LSR F2");
		ck(m_mclk==6144000,"MCLK 6.144"); w(a,0x21,{0x20}); ck(m_mclk==4096000,"MCLK 4.096");
		w(a,0x20,{1}); ck(m_mclk==4096000,"INIT2 one write ignored"); w(a,0x20,{1}); ck(m_mclk==1536000,"INIT2 second write"); w(a,0x20,{0}); w(a,0x20,{0});
		w(a,0x20,{2}); r(a,0x21); w(a,0x20,{2}); ck(r(a,0x20)==0,"INIT2 interrupted sequence"); a.write(0,0x21);
		w(a,0xa4,{0x78}); a.hsw_w(1); next=attotime::from_msec(15); break;
	case 1: ck(!m_inta,"HSW debounce pending"); break;
	case 2: ck(m_inta,"HSW int"); ck(a.read(0)==0x20,"IR LIU"); ck(!m_inta,"INT cleared"); ck(r(a,0xa1)==0xc0,"LSR HSW"); ck(r(a,0xa1)==0x40,"LSR cleared on read");
		a.hsw_w(0); next=attotime::from_msec(3); break;
	case 3: a.hsw_w(1); next=attotime::from_msec(30); break;
	case 4: ck(!m_inta,"HSW bounce ignored");
		for(auto *d:{&a,&b}){ d->read(0); w(*d,0xa4,{0x58}); w(*d,0x84,{0x80,0}); w(*d,0x8f,{0x00}); w(*d,0x21,{0x02}); w(*d,0xa3,{0x40}); } break;
	case 5: ck((r(a,0xa1)&0x0f)==(1|8),"F3 reached"); ck(m_inta&&a.read(0)==0x20,"F3 interrupt"); w(a,0xa3,{0x50}); next=attotime::from_msec(2); break;
	case 6: ck(m_info[0]==1&&(r(a,0xa1)&7)==2,"F4 INFO 1"); a.info_w(5); next=attotime::from_usec(400); break;
	case 7: ck(m_info[0]==0&&(r(a,0xa1)&7)==3,"F5 INFO 0"); a.info_w(2); b.info_w(2); next=attotime::from_msec(2); break;
	case 8: ck(m_info[0]==3&&(r(a,0xa1)&7)==4,"F6 INFO 3"); w(a,0xa3,{0x40}); a.info_w(4); b.info_w(4); next=attotime::from_msec(2); break;
	case 9: { ck((r(a,0xa1)&0x17)==(5|0x10),"F7 reached with AR cleared (F6: T3 expiry then resync)"); a.read(0); r(a,0xa1); b.read(0); ck((r(b,0xa1)&7)==5,"B F7");
		a.info_w(5); next=attotime::from_msec(1); break; }
	case 10: ck((r(a,0xa1)&0x37)==(6|0x30),"F8 lost framing"); a.info_w(4); next=attotime::from_msec(2); break;
	case 11: ck((r(a,0xa1)&7)==5,"F8 to F7"); a.info_w(0); next=attotime::from_msec(1); break;
	case 12: ck((r(a,0xa1)&0x1f)==(1|0x18),"F7 to F3 on INFO 0"); a.info_w(4); next=attotime::from_msec(2); break;
	case 13: ck((r(a,0xa1)&7)==5,"activated by NT"); a.read(0);
		// transmission with 10 bytes, normal FIFO
		w(a,0x87,{0xff}); w(a,0x8e,{0x7f}); w(a,0x86,{0x8b}); for(auto x:{0xfc,0xff,3,0x0f,0x7e,0xff,0xff,0x1f}) a.write(4,x); ck(!(a.read(7)&0x10),"TX FIFO full"); w(a,0x85,{8,0}); m_up.clear(); next=attotime::from_msec(8); break;
	case 14: { ck(a.read(2)&0x40,"end of valid packet"); ck(r16(a,0x85)==0,"DTCR 0"); ck(a.read(3)==0,"no error"); u8 s=a.read(7); ck((s&0x18)==0x18,"last byte transmitted"); auto f=decode(); ck(f.size()==1,"one frame"); std::vector<u8> e={0xfc,0xff,3,0x0f,0x7e,0xff,0xff,0x1f}; u16 c=fcs(e); e.push_back(c); e.push_back(c>>8); ck(f.size()&&f[0]==e,"frame contents and FCS"); 
		// TAR, back to back
		w(a,0x83,{0x11,0x22}); w(a,0x86,{0x84}); a.write(4,0x33); w(a,0x85,{1,0}); m_up.clear(); next=attotime::from_usec(2700); break; }
	case 15: ck(r16(a,0x85)==0,"DTCR zero during first"); a.write(4,0x44); w(a,0x85,{1,0}); next=attotime::from_usec(1); break;
	case 16: ck(!(a.read(2)&0x40),"no end between"); next=attotime::from_msec(9); break;
	case 17: { ck(a.read(2)&0x40,"end after second"); auto f=decode(); ck(f.size()==2&&f[0][0]==0x11&&f[0][1]==0x22&&f[0][2]==0x33&&f[1][2]==0x44&&f[1].size()==5,"TAR back-to-back"); 
		// underrun
		w(a,0x86,{0x80}); a.write(4,1); w(a,0x85,{5,0}); next=attotime::from_msec(8); break; }
	case 18: ck(a.read(3)==0x80,"underrun"); ck(a.read(2)&0x80,"abort sent"); 
		// collision with B: both send, different data
		for(auto x:{0xfc,0xff,0x55}) a.write(4,x); for(auto x:{0xfc,0xfd,0x55}) b.write(4,x); w(a,0x85,{3,0}); w(b,0x85,{3,0}); m_up.clear(); next=attotime::from_msec(8); break;
	case 19: ck(a.read(3)==0x04,"A lost (sends one over zero)"); ck(!(a.read(2)&0x40),"A no end"); ck(b.read(3)==0&&(b.read(2)&0x40),"B finished");
		// receive: broadcast, with threshold 4
		w(a,0x21,{0}); w(a,0x8f,{0x02}); w(a,0x21,{2}); w(a,0x86,{0x8a}); w(a,0x8e,{0x03}); w(a,0x87,{0xff}); w(a,0x82,{0,0,0}); a.read(0); a.read(2);
		nt(frame({0xfe,0xff,0x03,0x10,0x20})); next=attotime::from_usec(2600); break;
	case 20: ck(a.read(2)==0x05,"VA and reception in progress"); ck(r(a,0x91)==8,"ASR"); ck(!(a.read(7)&2),"bytes held"); a.read(0); next=attotime::from_msec(5); break;
	case 21: { ck(m_inta,"int"); u8 ir=a.read(0); ck((ir&6)==6,"threshold and EORP"); ck(a.read(2)==2,"DSR1 EORP"); ck(r16(a,0x89)==5,"DRCR 5"); for(auto x:{0xfe,0xff,0x03,0x10}) ck(a.read(4)==x,"byte"); ck(!(a.read(7)&1),"not last"); ck(a.read(4)==0x20,"byte last"); u8 s=a.read(7); ck((s&3)==1,"last byte status"); ck(a.read(3)==0,"no errors"); 
		ck(s&0x20,"mark idle");
		auto f=frame({0xfe,0xff,0x03,0x10},true); nt(f); next=attotime::from_msec(6); break; }
	case 22: ck(a.read(3)==0,"DER not yet"); for(int i=0;i<4;i++) a.read(4); ck(a.read(3)==8,"FCS error"); r16(a,0x89); 
		nt(frame({0xfe,0xff})); next=attotime::from_msec(6); break;
	case 23: a.read(4); ck(a.read(3)==0,"no error before last byte"); a.read(4); ck(a.read(3)==0x20,"underflow"); r16(a,0x89); nt(frame({0xfe,0xff,0x03,0x10},false,3)); next=attotime::from_msec(6); break;
	case 24: { for(int i=0;i<4;i++) a.read(4); u8 d=a.read(3); ck(d&2,"non-integer"); r16(a,0x89); nt(frame({0xfc,0x43,0x03,0x10})); next=attotime::from_msec(6); break; }
	case 25: ck(!(a.read(7)&2)&&!(a.read(2)&3),"no address match"); w(a,0x81,{0xfe,0,0}); w(a,0x82,{0x43,0,0}); w(a,0x86,{0x9a}); nt(frame({0xfc,0x43,0x03,0x10})); next=attotime::from_msec(6); break;
	case 26: ck((a.read(2)&3)==3&&r(a,0x91)==1,"C/R ignored, ASR 1"); r16(a,0x89); for(int i=0;i<4;i++) a.read(4); ck((a.read(7)&3)==1,"read"); a.read(3);
		// three short packets, shared flags
		{ std::vector<u8> v; for(int i=0;i<3;i++){ auto f=frame({0xfe,0xff,(u8)(i+1)}); if(i) f.erase(f.begin(),f.begin()+8); v.insert(v.end(),f.begin(),f.end()); } nt(v); } next=attotime::from_msec(12); break;
	case 27: { u8 s=a.read(7); ck((s&0x84)==0x84,"second packet, third lost"); ck((a.read(2)&3)==3,"first status"); ck(!(a.read(2)&3),"held"); a.read(4);a.read(4); ck(a.read(4)==1,"p1"); ck(a.read(7)&1,"p1 last"); ck(r16(a,0x89)==3,"cnt1"); ck((a.read(2)&3)==3,"second status"); a.read(4);a.read(4);ck(a.read(4)==2,"p2"); ck(r16(a,0x89)==3,"cnt2"); ck(!(a.read(7)&0x82),"empty"); 
		a.read(7); std::vector<u8> p={0xfe,0xff}; for(int i=0;i<12;i++) p.push_back(i); nt(frame(p)); next=attotime::from_msec(12); break; }
	case 28: ck((a.read(2)&2),"overrun end"); ck(r16(a,0x89)==8,"overrun count"); for(int i=0;i<8;i++) a.read(4); ck(a.read(3)==0x40,"overrun");
		w(a,0x84,{4,0}); nt(frame({0xfe,0xff,1,2,3,4})); next=attotime::from_msec(8); break;
	case 29: for(int i=0;i<4;i++) a.read(4); ck(a.read(3)==0x10&&!(a.read(7)&2),"overflow"); ck(r16(a,0x89)==4,"overflow count"); w(a,0x84,{0x80,0});
		{ auto f=frame({0xfe,0xff,1,2,3,4}); f.resize(48); for(int i=0;i<10;i++) f.push_back(1); nt(f);} next=attotime::from_msec(8); break;
	case 30: { int n=0; while(a.read(7)&2){a.read(4);n++;} ck(n>0&&a.read(3)==1,"received abort"); r16(a,0x89); std::vector<u8> v; for(int i=0;i<60;i++) flag(v); nt(v); next=attotime::from_msec(10); break; }
	case 31: ck(a.read(7)&0x40,"flag idle"); next=attotime::from_msec(40); break;
	case 32: ck((a.read(7)&0x60)==0x20,"mark idle again"); w(a,0x8e,{0x83}); nt(frame({0xfe,0xff,5})); next=attotime::from_msec(6); break;
	case 33: ck(r16(a,0x89)==5,"FCS in FIFO"); for(int i=0;i<5;i++) a.read(4); ck(a.read(3)==0,"ok"); 
		// DSC loopback without line, extended FIFO
		w(a,0xa3,{0}); a.info_w(0); w(a,0x21,{0}); w(a,0x92,{3}); w(a,0x8f,{0x0f}); w(a,0x8e,{3}); w(a,0x21,{2}); w(a,0xa4,{1}); w(a,0x86,{0x8b}); ck(a.read(2)&8,"loopback status"); for(int i=0;i<16;i++) a.write(4,i<2?0xfe + i:i); w(a,0x85,{16,0}); a.read(0); next=attotime::from_msec(6); break;
	case 34: ck(!(a.read(0)&1),"no tx threshold before 14 free"); next=attotime::from_msec(10); break;
	case 35: ck(a.read(0)&1,"tx threshold"); ck(r16(a,0x89)==16,"loopback count"); { bool ok=true; for(int i=0;i<16;i++) ok&=a.read(4)==(i<2?0xfe + i:i); ck(ok&&a.read(3)==0,"loopback data"); }
		// power-down
		w(a,0xa4,{0x20}); r(a,0xa1); a.read(0); w(a,0x21,{3}); ck((r(a,0x21)&3)==0,"power-down needs INIT2"); w(a,0x20,{0x20}); w(a,0x20,{0x20}); w(a,0x21,{3}); next=attotime::from_msec(1); break;
	case 36: ck(m_mclk==0,"MCLK stopped"); a.hsw_w(0); next=attotime::from_msec(20); break;
	case 37: ck(m_mclk==6144000&&(r(a,0x21)&3)==0,"woken by HSW"); ck(m_inta,"int"); a.read(0); w(a,0x21,{3}); next=attotime::from_msec(1); break;
	case 38: ck(m_mclk==0,"stopped"); a.write(0,0); ck(m_mclk==6144000,"woken by write"); { w(a,0x8a,{0}); u16 x=r(a,0x8a); u16 y=r(a,0x8a); ck(x==y,"RNG stops on read"); }
		printf("failures %d\n",m_fail); machine().schedule_exit(); return;
	}
	m_script->adjust(next);
}
static INPUT_PORTS_START(dsctest) INPUT_PORTS_END
void dsctest_state::dsctest(machine_config &config)
{
	AM79C30A(config,m_a,12'288'000); AM79C30A(config,m_b,12'288'000);
	m_a->int_callback().set([this](int s){m_inta=s;}); m_a->mclk_callback().set([this](u32 d){m_mclk=d;});
	m_a->info_callback().set([this](u8 d){m_info[0]=d;}); m_b->info_callback().set([this](u8 d){m_info[1]=d;});
	m_a->dch_in_callback().set(FUNC(dsctest_state::ina)); m_b->dch_in_callback().set(FUNC(dsctest_state::inb));
	m_a->dch_out_callback().set(FUNC(dsctest_state::outa)); m_b->dch_out_callback().set(FUNC(dsctest_state::outb));
}
ROM_START(dsctest) ROM_END
} // anonymous namespace


SYST(1996, eurit30, 0, 0, eurit30, eurit30, eurit_state, empty_init, "Ascom", "Eurit 30", MACHINE_NOT_WORKING | MACHINE_NO_SOUND)

SYST(1996, dsctest, 0, 0, dsctest, dsctest, dsctest_state, empty_init, "Test", "Test", MACHINE_NO_SOUND)
