!
!        read Euref GPS format weekly files and decode and write out in station by station 
!        Stand in EUR directory Indata contains the gpsweek files and Stat_data
!        contain the output station files with tropo solution for one gpsweek at a time
!
!
!
       Parameter(npstn=500,npmonths=12,npdays=31,nptpd=72)
       Parameter(nptimes=npdays*nptpd,npstatmax=500)
       Parameter(npcount=9000,nptimmax=65000,npmaxlines=399000)
!
       Parameter(npstnummax=500,npyearmax=28,npmonthmax=12)
       Parameter(npmaxtim=500)
!
       Dimension ZTD(npstnummax,npyearmax,npmonths,npdays,0:23,2)
       Dimension ZSTD(npstnummax,npyearmax,npmonths,npdays,0:23,2)
       Dimension INOBS_PDAY(npstnummax,npyearmax,npmonths,npdays)
       Dimension ZLON(npstnummax), ZLAT(npstnummax), ZHEIGHT(npstnummax), &
                 ZERR(npstnummax)
       Dimension istatidlist(npstnummax),iverstid(npstnummax)
       Dimension ndaypm(12), ispecstlist(npstatmax) 
       Dimension inobs(npstatmax)
       Dimension iyearnum(npyearmax)
       Dimension IYEARS(npstnummax,npyearmax),INOFYEARS(npstnummax)

       Character yofile*68,yoline*80,yostat*4,yodum1*1,yodum2*1
       Character YSTAT(npstnummax)*4,yometh*6
       Character YOSTYYMMDD*32,yogpsweek*4,yostep*1
       Logical loselect, lofound, loallstat, loerr , loprint
       Logical loselectm, loselectd, loselecth,lo_allstations,lo_instations
       Logical lo_alldata,lo_indata 
       real*8 zjuldate,zd
       integer (SELECTED_INT_KIND(10)) IYMDH, IYMDHS,IYMDHE
!
       Data nspstatlist /99/
       Data yoline /'                                                                    '/

Data illunit /1/
Data lu1 /99/, lu2 /2/, ioutun /10/ , intimpd /4/
Data iyearfirst/1996/
Data iyearlast/2014/
Data ndaypm / 31 , 28 , 31 , 30 , 31 , 30 , &   
             31 , 31 , 30 , 31 , 30 , 31 /
!
!
!
!      1.  Read file fort.1 which is the eurnnnnn.tro file nnnnn=gps week and first find
!          station list, read and decode and write out to be compared with the whitelist 
!
          call getarg(1,yogpsweek)
          call getarg(2,yostep)
         write(6,'(" GPS week ",A)') yogpsweek
         write(6,'(" Step number (staion list or station data ",A)') yostep
         if(yostep.eq.'1') then
          print *,' Step one, find station list '
         else if(yostep.eq.'2') then
          print *,' Step two station list and station data '
         else 
           stop 'wrong argument, 1 or 2'
         endif

!script to process the  | separated coloumns and remove empty line
!cat $file | sed -e  /^$/d -e  s'/|//g' -e s'/-/ /g' -e s'/:/ /g' > ${file}.txt

!        Open(illunit,file='sites_R2_EUR.txt')

         ifilenum=1

         YOSTYYMMDD='Indata/'//yogpsweek//'/eur'//yogpsweek//'7.tro'

         write(6,'(1X,A24)') YOSTYYMMDD
         Open(ifilenum,iostat=ierr,file=YOSTYYMMDD)
         if(ierr.ne.0) then
           print *,' open err ',ierr
           stop 'open err'
         endif



        ISTAT=0
        lo_instations=.false.
        lo_allstations=.false.
all_station_loop:   Do jline=1,npmaxlines
        read (1,'(A80)',end=91) yoline
        write(6,'(A80)') yoline
!      Find station location section
        if(yoline(1:8).EQ.'+SITE/ID' ) then
          print *, 'found station coord'
          lo_instations=.true.
          print *,'one line',' site id '
          read (1,'(A80)') yoline
          write(6,'(A80)') yoline
          print *,'one line',' code pt '
          read (1,'(A80)') yoline
          write(6,'(A80)') yoline
          print *,'one line', 'first ystat '
        endif

!      Decode the station locations
        if(lo_instations) then
          if(yoline(1:8).NE.'-SITE/ID' .and. .not.lo_allstations) then
           ISTAT=ISTAT+1
          write(6,'(A80,I8)') yoline, ISTAT
           read(yoline,'(1X,A4,38X,I4,I3,F5.1,I4,I3,F5.1,F8.1)')   &
     &        YSTAT(ISTAT),ilond,ilonm,zlons,ilatd,ilatm,zlats,ZHEIGHT(ISTAT)
             ZLAT(ISTAT)=FLOAT(ILATD)+FLOAT(ILATM)/60.+ZLATS/3600.
             ZLON(ISTAT)=FLOAT(ILOND)+FLOAT(ILONM)/60.+ZLONS/3600.
           write(6,'(1X,A4,38X,I4,I3,F5.1,I4,I3,F5.1,4F8.1)')   &
     &     YSTAT(istat),ilond,ilonm,zlons,ilatd,ilatm,zlats,  &
     &     ZLAT(ISTAT),ZLON(ISTAT),ZHEIGHT(ISTAT)
          else
          print *,' reached end of station list',ISTAT
          instat=ISTAT
          lo_allstations=.true.
          lo_instations=.false.
          exit  all_station_loop
          endif

         endif
        if(jline.eq.npmaxlines) stop 'npmaxlines'
         enddo all_station_loop

        go to 92
  91    continue
        print *,' end of file '
  92    continue

!        stop ' for now'

!     Write local in time station list - to be merged to create a white list and
!     then thinned and checked for time continuity



         ifilenum=10

         YOSTYYMMDD='Indata/'//yogpsweek//'/'//yogpsweek//'.stat_list'
         write(6,'(1X,A24)') YOSTYYMMDD
         Open(ifilenum,iostat=ierr,file=YOSTYYMMDD)
         if(ierr.ne.0) then
           print *,' open err ',ierr
           stop 'open err'
         endif

        Do jstat=1,instat
         if(jstat.gt.npstnummax) stop ' too many stn '

         instat=jstat
         print  *, instat,YSTAT(JSTAT),ZLON(JSTAT),ZLAT(JSTAT),ZHEIGHT(JSTAT)
!      white list file
       zdts=60; zbias=0.; zstd0=15; zobserr=0.01
          write(10,'(1X,A4,1X,2F10.3,F9.2,F6.0,4F8.4)')  &
             YSTAT(JSTAT),ZLAT(JSTAT),ZLON(JSTAT),ZHEIGHT(JSTAT), &
            zdts,zbias,zstd0,zobserr

        enddo

         if(yostep.eq.'1') then
          print *,' Step one, wrote station list '
          stop ' step one only'
         endif

         print *,' while white instat ',instat


!   
!       Read tropo solutions ZTD and std and decode data/time and write out
!       continue reading the gpsweek file 
!

        lo_indata=.false.
        lo_alldata=.false.
         lo_allstations=.false.
         ISTAT=0
       print *,' station loop'
tro_station_loop:   Do jline=1,npmaxlines
        read (1,'(A80)',end=191) yoline
!        write(6,'(A80,I8)') yoline,jline
!      Find troposheric solut section
!        TROP/SOLUTION start
!        only start of section
        if(yoline(1:14).EQ.'+TROP/SOLUTION') then
             print *, 'found troposheric solution'
             read (1,'(A80)') yoline    
             print *,'one line',' site ep '
             write(6,'(A80)') yoline
             read (1,'(A80)') yoline
             lo_indata=.TRUE.
             print *,'one line', 'first ystat '
             write(6,'(A80)') yoline
          endif

!      Decode the station data    
!      For second station start here

       if(lo_indata .and. yoline(1:14).NE.'-TROP/SOLUTION' .and. .not.lo_allstations) then
           ISTAT=ISTAT+1
           print *,' station number',ISTAT

           IDATA=0


! cat Indata/$gpsweek/$gpsweek.stat_list | awk '{ print $1 }' >EUR_stat
! for station in $( cat EUR_stat ) do
! [ -d Stat_data/${station} ] || { echo "New station" $station ; mkdir
! Stat_data/${station} ;}
! done


         ifileun=11
!                stations: write each station's data week by week to 
!              concatinate later
         YOSTYYMMDD='Stat_data/'//YSTAT(ISTAT)//'/'//yogpsweek//'.tro'
         write(6,'(1X,A24)') YOSTYYMMDD
         Open(ifileun,iostat=ierr,file=YOSTYYMMDD)
         if(ierr.ne.0) then
           print *,' open err ',ierr
           stop 'open err'
         endif


data_list_loop:     DO jtime=1,npmaxtim

!             print *, ' jtime ',jtime
!               read (1,'(A80)') yoline    
             IDATA=IDATA+1

             read(yoline,'(1X,A4)')          yostat
             if(yostat.ne.YSTAT(ISTAT)) then
                   write(6,'(1X,I4,1X,A4,1X,A4)') ISTAT,yostat,YSTAT(ISTAT)
                   print *, ' station id does not match location list'
                   stop ' station id mismatch '
                endif
              write(6,'(A80,2I8)') yoline, ISTAT,jtime
              read(yoline,'(1X,A4,1X,I2,1X,I3,1X,I5,1X,F6.1,1X,F4.1,2(1X,I2))')   &
     &        yostat,iyy,idoy,iss,zztd,zzstd
!              print  *,yostat,iyy,idoy,iss,zztd,zzstd
              if(yostat.ne.YSTAT(ISTAT)) then
               print *, ' station id does not match location list in data'
               stop ' station id mismatch in data'
              endif


               iyear=2000+iyy
               if(iyy.gt.70) iyear=1900+iyy
                icendate=julian_date(iyear,1,1)
!               print *,iyear,icendate,idoy
                call get_ymd(icendate,iyyyy,imm,idd)
!               write(6,'(1X,2I10,3I6)') icendate,icendate,iyyyy,imm,idd
                icplus=icendate+idoy-1
                call get_ymd(icplus,iyyyy,imm,idd)
!                write(6,'(1X,2I10,3I6)') icendate,icplus,iyyyy,imm,idd


                ihour=iss/3600
                imin=mod(iss,3600)/60
                isec=mod(iss,60)
!                write(6,'(1X,2I10,3I6,2I3)') icendate,icplus,iyyyy,imm,idd,ihour,imin 

               write(6,'(1X,A4,1X,I4,5(1X,I2),1X,F6.1,1X,F4.1)')   &
     &         yostat,iyyyy,imm,idd,ihour,imin,isec,zztd,zzstd 


!               write(ifileun,'(1X,A4,1X,I4,5(1X,I2),1X,F6.1,1X,F4.1)')   &
!     &         yostat,iyyyy,imm,idd,ihour,imin,isec,zztd,zzstd 
               write(ifileun,'(1X,I4,5(1X,I2),2X,F6.1,3X,F4.1)')   &
     &         iyyyy,imm,idd,ihour,imin,isec,zztd,zzstd 

 

              read (1,'(A80)') yoline
!              write(6,'(A80)') yoline
              if(yoline(1:1).EQ.'*') then
                print *,' reached end of data for one station ',jtime
                close(ifileun)
                indata=jtime
                exit  data_list_loop
              endif
  
         enddo data_list_loop
            print *,' reached end of data ',IDATA,indata

       else if (yoline(1:14).EQ.'-TROP/SOLUTION') then
!        TROP/SOLUTION end   
            print *,' reached end of station data',ISTAT
            instat=ISTAT
            lo_allstations=.true.
!            lo_instations=.false.
            lo_indata=.false.
            exit tro_station_loop

       endif


       if(jline.eq.npmaxlines) stop 'npmaxlines'
!       print *,' end of tro station lopp ',jline

       enddo tro_station_loop

        go to 192
 191    continue
        print *,' end of file '
 192    continue




       stop ' Completed '

       end


