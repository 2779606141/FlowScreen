// Compile with PanelUsb.cs and /unsafe. No device is opened.
using System;
using System.IO;

static class PanelUsbChecks {
    static void Check(bool pass) {if(!pass)throw new Exception("MS9132 assertion failed");}
    static void Main() {
        foreach(string bad in new[]{"", "OTHERXX0480*0480", "VMAXB050360*0960","MCVKC030480*0480","VMAXB050480*048"}) {
            try{PanelUsb.Identify(bad);throw new Exception("Unknown panel accepted");}
            catch(InvalidDataException){}
        }
        foreach(string id in new[]{"VMAXB050480*0480","MCVKA120480*0480","MCVKC030360*0960"}) {
            var p=PanelUsb.Identify(id);
            int w=p.width,h=p.height;
            Check((p.rotation==90)==id.StartsWith("VMAX"));
            Check(p.mode==(w==360?160:143));
            byte[] packet=PanelUsb.Envelope(w,h), bgra=new byte[w*h*4];
            Check(packet.Length==w*h*2+16 && packet[0]==255 && packet[packet.Length-7]==192);
            Check((packet[5]*16+packet[6]/16)==w && (packet[6]%16*256+packet[7])==h);
            for(int row=0;row<h;row++)for(int col=0;col<w;col++) {
                int i=4*(row*w+col);
                byte value=(byte)((row*31+col*17)%256);
                bgra[i]=bgra[i+1]=bgra[i+2]=value;
            }
            PanelUsb.Encode(bgra,p,packet);
            for(int row=0;row<h;row++)for(int col=0;col<w;col++) {
                int j=8+2*(row*w+col);
                int source=p.rotation==90?((h-col-1)*w+row):(row*w+col);
                Check(packet[j]==128 && packet[j+1]==16+(220*bgra[source*4]+128)/256);
            }
            Console.WriteLine(p+" OK");
        }
    }
}
