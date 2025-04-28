import sys, os, time
from urllib.request import urlopen
import re
import gzip

def open_tro_file(fn):
    with open(fn) as trofile:
        tro=trofile.readlines()
        return tro

def block(tro_file,block_name):
    b=""
    bb=False

    for l in tro_file:
        if l.strip().startswith('-'):
            bb=False
        if bb==True:
            b+=l
        if l.strip() == '+'+block_name:
            bb=True
    return b

def dec_to_3(dd):
    mult = -1 if dd < 0 else 1
    mnt,sec = divmod(abs(dd)*3600, 60)
    deg,mnt = divmod(mnt, 60)
    return int(mult*deg), int(mult*mnt), mult*sec

def conv_site_old(tro):
    b=block(tro,'SITE/ID')
    b=b.split('\n')
    n_header=b[0]
    n_header_pos=[pos for pos, char in enumerate(n_header) if char == ' ']
    conv="+SITE/ID\n"
    conv+="*CODE PT __DOMES__ T _STATION DESCRIPTION__ APPROX_LON_ APPROX_LAT_ _APP_H_\n"
    for l in b[1:-1]:
        CODE=l[0:n_header_pos[1]].lstrip()[0:4] #[2:6]
        PT=l[n_header_pos[0]+1:n_header_pos[1]-1]
        DOMES=l[n_header_pos[1]+1:n_header_pos[2]]
        T=l[n_header_pos[2]+1:n_header_pos[3]]
        DESC=l[n_header_pos[3]+1:n_header_pos[4]]
        lat=l[n_header_pos[5]+2:n_header_pos[6]]
        lon=l[n_header_pos[4]+2:n_header_pos[5]]
        lat_d_h_m=dec_to_3(float(lat))
        lon_d_h_m=dec_to_3(float(lon))
        POS="%3i%3i%5.1f %3i%3i%5.1f"%(lon_d_h_m[0],lon_d_h_m[1],lon_d_h_m[2],lat_d_h_m[0],lat_d_h_m[1],lat_d_h_m[2])
        #POS="%s %s %s %s %s %s"%(lon_d_h_m[0],lon_d_h_m[1],lon_d_h_m[2],lat_d_h_m[0],lat_d_h_m[1],lat_d_h_m[2])
        APP_H=float(l[n_header_pos[6]:n_header_pos[7]])
        conv+=" %s  %s %s %s %s %s %s\n"%(CODE,PT,DOMES,T,DESC,POS,APP_H)
    conv+="-SITE/ID\n"
    
    return conv


def conv_site(tro):
    # list to keep all stn ids
    id_list = []

    b = block(tro, 'SITE/ID')
    b = b.split('\n')
    n_header = b[0]

    # some files contain an extra blank. Handle this.
    blanks = False
    if n_header.startswith(" "):
        n_header = n_header[1:-1]
        blanks = True

    n_header_pos = [pos for pos, char in enumerate(n_header) if char == ' ']

    # sometimes lon, lat sometimes lat, lon
    latfirst = False
    hdr_ll_tst_str = n_header[n_header_pos[4] + 1:n_header_pos[5]]
    if "LAT" in hdr_ll_tst_str:
        latfirst = True

    conv = "+SITE/ID\n"
    conv += "*CODE PT __DOMES__ T _STATION DESCRIPTION__ APPROX_LON_ APPROX_LAT_ _APP_H_\n"
    for l in b[1:-1]:
        if blanks:
            l = l[1:-1]

        # cut out station name (DESC) bcs this can contain blanks
        DESC = l[n_header_pos[3] + 1:n_header_pos[4]]
        if blanks:
            DESC = DESC[:-1]

        # split the remains wo DESC
        l2 = l[0:n_header_pos[3]] + l[n_header_pos[4]:]
        CODEstr, PT, DOMES, T, lon, lat, appstr, geoidhgt = l2.strip().split()
        CODE = CODEstr.lstrip()[0:4]
        if latfirst:
            lat, lon = lon, lat
        lat_d_h_m = dec_to_3(float(lat))
        lon_d_h_m = dec_to_3(float(lon))
        POS = "%3i%3i%5.1f %3i%3i%5.1f" % (lon_d_h_m[0], lon_d_h_m[1], lon_d_h_m[2], lat_d_h_m[0], lat_d_h_m[1], lat_d_h_m[2])
        # POS="%s %s %s %s %s %s"%(lon_d_h_m[0],lon_d_h_m[1],lon_d_h_m[2],lat_d_h_m[0],lat_d_h_m[1],lat_d_h_m[2])
        APP_H = float(appstr)
        conv += " %s  %s %s %s %s %s %7.1f\n" % (CODE, PT, DOMES, T, DESC, POS, APP_H)

        # append stn id (CODE) to list
        if CODE not in id_list:
            id_list.append(CODE)
        
    conv += "-SITE/ID\n"
    
    return conv, id_list


def conv_tropsoln(tro, stnid_list):
    # a set to keep any missing stn ids
    miss_stnids_set = set()
    
    b=block(tro,'TROP/SOLUTION')
    b=b.split('\n')
    n_header=b[0]
    n_header_pos=[pos for pos, char in enumerate(n_header) if char == ' ']
    site_old=""
    conv="+TROP/SOLUTION\n"
    conv+="*SITE ___EPOCH____ TROTOT _SIG #T #D\n"
    for l in b:
        SITE=l[0:n_header_pos[1]].lstrip()[0:4]#[2:6]
        l=l.split()
        
        if len(l)>8 and l[2]!='TROTOT':
            E=l[1][2:]
            TOT=l[2]
            SIG=l[3]
            T=l[7]
            D=l[8]

            # check if stn is present in site/id section. Otherwise skip it and add to misslist.
            if SITE in stnid_list:
                if site_old==SITE or site_old=="":
                    conv+=" %s %s %s  %s  %s  %s\n"%(SITE,E,TOT,SIG,T,D)
                else:
                    conv+="*\n %s %s  %s %s  %s  %s\n"%(SITE,E,TOT,SIG,T,D)
            else:
                miss_stnids_set.add(SITE)
            
            site_old=SITE
            
    conv+="-TROP/SOLUTION\n"
    
    if len(miss_stnids_set) > 0:
        print("this/these stn ids are not in present in SITE/ID section of tro file and will be discarded:")
        print(miss_stnids_set)
    
    return conv


def strip_tro_file(fn,res):
    tro=open_tro_file(fn)
    site_id, stn_list = conv_site(tro)
    data = conv_tropsoln(tro, stn_list)
    with open(res,'w') as resfile:
        resfile.write(site_id)
        resfile.write(data)

def main():
    pattern_old = re.compile('eur[0-9][0-9][0-9][0-9]7.tro.Z')
    pattern_new = re.compile('EUR0OPSFIN_[0-9][0-9][0-9][0-9][0-9][0-9][0-9]0000_07D_01H_TRO.TRO.gz')
    site="https://igs.bkg.bund.de/root_ftp/EUREF/products/"
    if sys.argv[1]=='conv':
        fn_infile=sys.argv[2]
        fn_outfile='Indata/'+sys.argv[3]+'/'
        if not os.path.exists(fn_outfile):
            os.makedirs(fn_outfile)
        
        strip_tro_file(fn_infile,fn_outfile+'eur'+sys.argv[3]+'7.tro')
    elif sys.argv[1]=='download':
        for w in range(int(sys.argv[2]),int(sys.argv[3])+1):
            url=site+str(w)

            found = "" 
            for tries in range(5):
                try:
                    found = pattern_old.findall(urlopen(url).read().decode('utf-8'))
                except:
                    print(f"Retry {tries}/4 finding files of old type")
                    time.sleep(1)
                else:
                    break

            found_n = "" 
            for tries in range(5):
                try:
                    found_n = pattern_new.findall(urlopen(url).read().decode('utf-8'))
                except:
                    print(f"Retry {tries}/4 finding files of new type")
                    time.sleep(1)
                else:
                    break

            #found_n = pattern_new.findall(urlopen(url).read().decode('utf-8'))
            if len(found)>0:
                print(f"Found file: {site}/{w}/{found[0]}")
            elif len(found_n)>0:
                print(f"Found file (new): {site}/{w}/{found_n[0]}")
                for tries in range(10):
                    try:
                        u=urlopen(f"{site}/{w}/{found_n[0]}").read()
                        #f=gzip.decompress(urlopen(f"{site}/{w}/{found_n[0]}").read())
                    except:
                        print(f"Failure nr. {tries} - Retry download")
                        time.sleep(1)
                    else:
                        print("Success download")
                        break
                f=gzip.decompress(u)
                with open(f"./Trofiles/not_conv_eur{w}7.tro",'w') as tro:
                    print(f.decode(),file=tro)
            else:
                print(f"Found nothing: {w}")


if __name__ == '__main__':
    sys.exit(main())
