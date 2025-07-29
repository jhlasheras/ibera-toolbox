!
!        read EPN coloumn station data from Jan Dousa (Rosa Pacione)
!
!       open file gp no 
!       open file month no
!       read values store in array
!        read forest data 
!        read area definitions
!         search gridpoints and times aroiund damage 
!          store statistics of damage
!          read other times for those gridpoints and extract large values
!

!       Parameter(npstn=500,npmonths=12,npdays=31,nptpd=72)
       Parameter(npmonths=12,npdays=31,nptpd=72)
!       Parameter(nptimes=npdays*nptpd,npstatmax=500)
!       Parameter(npcount=9000,nptimmax=65000)
!
!       Parameter(npstnummax=400,npyearmax=38,npmonthmax=12)
       Parameter(npstnummax=400,npyearmax=24,npmonthmax=12)
       Parameter(npyearfirst=1996,npyearlast=2021)  ! only 24 years in memory
!    
!   Ludde aug 2024: Need after 2021. Not sure if more than 24 years alwd.
!       Parameter(npyearfirst=2010,npyearlast=2030)
!   run for the later period only , start fro 2019 something...
!
       Dimension ZTD(npstnummax,npyearmax,npmonths,npdays,0:23,2)
       Dimension ZSTD(npstnummax,npyearmax,npmonths,npdays,0:23,2)
       Dimension INOBS_PDAY(npstnummax,npyearmax,npmonths,npdays)        &
                       ,IOBS_DAYS_PMONTH(npstnummax,npyearmax,npmonths)  &
                        ,IOBS_TOT(npstnummax)
       Dimension ZLON(npstnummax), ZLAT(npstnummax), ZHEIGHT(npstnummax), &
                 ZERR(npstnummax)
       Dimension istatidlist(npstnummax),iverstid(npstnummax)
       Dimension ndaypm(12), ispecstlist(npstnummax) 
       Dimension inobs(npstnummax)
       Dimension iyearnum(npyearmax)
       Dimension IYEARS(npstnummax),INOFYEARS(npstnummax),IYEARPOINT(2500)

       Dimension IDATA(npstnummax,npyearmax,npmonths,npdays,0:23,2)

       Character yofile*68,yoline*80
       Character YSTAT(npstnummax)*4,yometh*6,YOLONGST*8
       Character YOSTYYMMDD*32
       Logical LYEAROBS(npstnummax,npyearmax)
       Logical loselect, lofound, loallstat, loerr , loprint , loendfile
       Logical loselectm, loselectd, loselecth
       real*8 zjuldate,zd
       integer (SELECTED_INT_KIND(10)) IYMDH, IYMDHS,IYMDHE
!
       Data nspstatlist /99/

Data illunit /1/
Data lu1 /99/, lu2 /2/, ioutsyn /10/ , intimpd /4/ , inobsunit /15/
Data iyearfirst/1996/
Data iyearlast/2014/
Data imonthfirst,imonthlast /1,12/
Data idayfirst,idaylast /1,31/
Data ihourfirst, ihourlast /00,23/
Data ndaypm / 31 , 28 , 31 , 30 , 31 , 30 , &   
             31 , 31 , 30 , 31 , 30 , 31 /
!
!
       print *, ' loallst  f or t ',' loprint '
       loallstat=.false.
       loendfile=.false.
       read *, loallstat,loprint
       print *, ' year first and last '
       read *,iyearfirst,iyearlast
       read *,imonthfirst,imonthlast
       read *,idayfirst,idaylast
       read *,ihourfirst,ihourlast

       IYMDHS=ihourfirst+idayfirst*100+imonthfirst*10000+iyearfirst*1000000
       IYMDHE=ihourlast+idaylast*100+imonthlast*10000+iyearlast*1000000

       if(loallstat) nspstatlist=npstnummax
       nspstatlist=npstnummax
!       initialise counters
!      1.  Read meta data - station list
!
        Open(illunit,file='sites_R2_EUR.txt')

!script to process the  | separated coloumns and remove empty line
!cat $file | sed -e  /^$/d -e  s'/|//g' -e s'/-/ /g' -e s'/:/ /g' > ${file}.txt

        Do jstat=1,nspstatlist
         if(jstat.gt.npstnummax) stop ' too many stn '
         inobs(jstat)=0
         INOFYEARS(jstat)=0
!         read(illunit,*,err=901,end=101)   &
         read(illunit,*,iostat=ierr)   &
       YSTAT(JSTAT),yometh,ZLAT(JSTAT),ZLON(JSTAT),ZHEIGHT(JSTAT)
!        print *,ierr,jstat,YSTAT(JSTAT),' ',yometh,ZLAT(JSTAT),ZLON(JSTAT),ZHEIGHT(JSTAT)

          if(ierr.gt.0) then
            print *,' error reading lon lat file'
            stop ' error read '
          endif

          if(ierr.lt.0) then 
            print *,' end of lon lat '
            loendfile=.true.
            exit
          endif

         instat=jstat
         print  *, instat,YSTAT(JSTAT),ZLON(JSTAT),ZLAT(JSTAT),ZHEIGHT(JSTAT)
!      white list file
       zdts=60; zbias=0.; zstd0=15; zobserr=0.01
          write(10,'(1X,A4,1X,2F10.3,F9.2,F6.0,4F8.4)')  &
             YSTAT(JSTAT),ZLAT(JSTAT),ZLON(JSTAT),ZHEIGHT(JSTAT), &
            zdts,zbias,zstd0,zobserr

        enddo
!        make sure to read all stations
          if(.not. loendfile ) stop ' not read all records yet - increase npstnummax '
         print *,' while white instat ',instat
!
       

!        loop over Stations
STATION_LOOP:  Do jstat=1,instat
       print *,' jstat ',jstat

!      open and read all the years,months,days

! original EUREF fils 
         YOSTYYMMDD='SHMI/'//yometh//'-'//YSTAT(jstat)//'.dat.txt'
! now do merged ones   
         YOSTYYMMDD='SMHI/'//yometh//'-'//YSTAT(jstat)//'.dat.txt'
         write(6,'(1X,A24)') YOSTYYMMDD
         Open(istdayun,iostat=ierr,file=YOSTYYMMDD)
         if(ierr.ne.0) then
           print *,' open err ',ierr
           stop 'open err'
         endif

!        read all years, months, days, times of data in one file and extract
!        what you want
 
!        loop over years
          icurryear=0
          iselyear=0
          iyearcount=0

!        loop over years
          do jyear=1,npyearmax
          IYEARS(jyear)=0
          do jmonth=1,12
          do jday=1,31
          INOBS_PDAY(jstat,jyear,jmonth,jday) = 0
          do jhour=1,23
          IDATA(jstat,jyear,jmonth,jday,jhour,1)=0
          IDATA(jstat,jyear,jmonth,jday,jhour,2)=0
          enddo
          enddo
          enddo
          enddo

          icurryear=0
          do jiyear=npyearfirst,npyearlast
          icurryear=icurryear+1
          IYEARS(icurryear)=jiyear
          IYEARPOINT(jiyear)=icurryear
          enddo

!  
!
!     get observations and store
!
!

   ALL_TIMES:        Do j=1,npyearmax*nptpd*npdays*npmonths 

!      print *,' in loop ', j
!jyear,jmonth,jday, jhour
!


          read(istdayun,*,iostat=ierr) iyear,imonth,iday,ihour,imin,isec,ztotdel,zstdev
          if(loprint) print *, iyear,imonth,iday,ihour,imin,isec,ztotdel,zstdev

          if(ierr.gt.0) then
            print *,' error reading data file'
            stop ' error read '
          endif

          if(ierr.lt.0) then 
            if(loprint) &
             print *,' end of data file ',' some data missing ',iyear,imonth,iday,ihour
            exit ALL_TIMES
         endif

          loselect=.false.
          loselectm=.false.
          loselectd=.false.
          loselecth=.false.

       IYMDH=ihour+iday*100+imonth*10000+iyear*1000000

       if(iyear.ge.iyearfirst .and. iyear.le.iyearlast ) then 

          if(imonthlast.ge.imonthfirst) then                         
            if(imonth.ge.imonthfirst .and. imonth.le.imonthlast) loselectm=.true.
          else
            if(imonth.ge.imonthfirst .or. imonth .le. imonthlast) loselectm=.true.
          endif

          if(idaylast.ge.idayfirst) then                         
            if(iday.ge.idayfirst .and. iday.le.idaylast) loselectd=.true.
          else 
            if(iday.ge.idayfirst .or. iday .le. idaylast) loselectd=.true.
          endif

          if(ihourlast.ge.ihourfirst) then                         
            if(ihour.ge.ihourfirst .and. ihour.le.ihourlast) loselecth=.true.
          else 
            if(ihour.ge.ihourfirst .or. ihour .le. ihourlast) loselecth=.true.
          endif
       endif

       if(loselectm .and. loselectd .and. loselecth ) loselect=.true.

       loselect=.false.
       if(IYMDH.GE.IYMDHS .AND. IYMDH.LE.IYMDHE) loselect=.true.

       if(loselect) then  
!                  write(6,'('' sel '',I6,I3,I3,I3,I3,I3,F12.5,F8.5)')  &
!                        iyear,imonth,iday,ihour,imin,isec,ztotdel,zstdev

       if(imin.eq.0) then
           iinhour=1
       else if(imin.eq.30) then
           iinhour=2
       else 
           print *,' only 0 or 30 min ',imin,isec
           stop ' odd minutes '
       endif

       if(iyear.gt.icurryear) then 
!       print *, ' iyearcount ', iyearcount,IYEARPOINT(iyear), iyear,npyearmaxd
            iyearcount=IYEARPOINT(iyear) 
            if(iyear.lt.npyearfirst .or. iyear.gt.npyearlast) &
                    stop ' years out of range'
            if(iyearcount.gt.npyearmax) stop 'npyearmax'
       endif
         if(loprint) &
           write(6,'(3I6,I3,I3,I3,I3,I3,F12.5,F8.5)')  jstat,iyearcount, &
           iyear,imonth,iday,ihour,imin,isec,ztotdel,zstdev,iinhour
       ZTD(jstat,iyearcount,imonth,iday,ihour,iinhour) = ztotdel
       ZSTD(jstat,iyearcount,imonth,iday,ihour,iinhour) = zstdev
       IDATA(jstat,iyearcount,imonth,iday,ihour,iinhour)=1
       INOBS_PDAY(jstat,iyearcount,imonth,iday) =   &
              INOBS_PDAY(jstat,iyearcount,imonth,iday) +1 

      endif



enddo ALL_TIMES



          do jyear=1,npyearmax
          do jmonth=1,12
          do jday=1,31
          do jhour=1,23
!          write(11,'(1X,6I4,2I3)') &
!            jstat,jyear,jmonth,jday,jhour,IDATA(jstat,jyear,jmonth,jday,jhour,1)& 
!             ,IDATA(jstat,jyear,jmonth,jday,jhour,2)
          enddo
          enddo
          enddo
          enddo


enddo STATION_LOOP

!  copy station list if all wanted
!
!  diagnostics
     do jstat=1,instat
!       print *,' jstat no of y ',jstat,INOFYEARS(jstat)
        IOBS_TOT(jstat)=0
        INOFYEARS(jstat)=0
     do jyear=iyearfirst,iyearlast
        iyear=jyear
        icurryear=IYEARPOINT(jyear)
     do jmonth=1,12
       if(mod(iyear,4).eq.0) & 
       then
        ndaypm(2)=29
!        print *, 'leap year', iyear
       else
        ndaypm(2)=28
       endif

          imonth=jmonth
          loselect=.false.
       if(iyear.ge.iyearfirst .and. iyear.le.iyearlast)  then 
          if(imonthlast.ge.imonthfirst) then                         
            if(imonth.ge.imonthfirst .and. imonth.le.imonthlast) loselect=.true.
          else
            if(imonth.ge.imonthfirst .or. imonth .le. imonthlast) loselect=.true.
          endif
       endif

      if(loselect) then
        write (6,'('' n obs per day in the month '',A6,2I7,I3)')     &
                          YSTAT(jstat),jyear,iyear,jmonth
        write (6,'(32I3)') (INOBS_PDAY(jstat,icurryear,jmonth,jday),jday=1,ndaypm(jmonth)) 
        IOBS_DAYS_PMONTH(jstat,icurryear,jmonth)=0
        iobstot=IOBS_TOT(jstat)
        do jday=1,ndaypm(jmonth)
        IOBS_DAYS_PMONTH(jstat,icurryear,jmonth)=IOBS_DAYS_PMONTH(jstat,icurryear,jmonth)+ &
                         INOBS_PDAY(jstat,icurryear,jmonth,jday)
        IOBS_TOT(jstat)=IOBS_TOT(jstat) + INOBS_PDAY(jstat,icurryear,jmonth,jday)
        enddo
        if(IOBS_TOT(jstat).GT.iobstot) LYEAROBS(jstat,icurryear)=.TRUE.
     endif

     enddo
     enddo
     enddo

!
!  diagnostics per month

     open(file='nobs_stat.dat',UNIT=inobsunit)

     do jstat=1,instat
!       print *,' jstat no of y ',jstat,INOFYEARS(jstat)
     do jyear=iyearfirst,iyearlast
        iyear=jyear
        icurryear=IYEARPOINT(jyear)
        if(LYEAROBS(jstat,icurryear)) INOFYEARS(jstat)=INOFYEARS(jstat)+1
     do jmonth=1,12
       if(mod(iyear,4).eq.0) & 
       then
        ndaypm(2)=29
!        print *, 'leap year', iyear
       else
        ndaypm(2)=28
       endif

          imonth=jmonth
          loselect=.false.
       if(iyear.ge.iyearfirst .and. iyear.le.iyearlast)  then 
          if(imonthlast.ge.imonthfirst) then                         
            if(imonth.ge.imonthfirst .and. imonth.le.imonthlast) loselect=.true.
          else
            if(imonth.ge.imonthfirst .or. imonth .le. imonthlast) loselect=.true.
          endif
       endif

      if(loselect) then
        write (6,'('' n obs per month '',A6,2I7,I3,I4)')     &
                          YSTAT(jstat),jyear,iyear,jmonth    &
                          ,IOBS_DAYS_PMONTH(jstat,icurryear,jmonth)
     endif


     enddo
     enddo
       write(inobsunit,'(1X,A4,1X,I8,I8)') YSTAT(jstat),IOBS_TOT(jstat),INOFYEARS(jstat)
     enddo
! end per month diagnostics

!
!  extra diagnostics
     do jyear=iyearfirst,iyearlast
        iyear=jyear
        icurryear=IYEARPOINT(jyear)
     do jmonth=1,12
       if(mod(iyear,4).eq.0) & 
       then
        ndaypm(2)=29
!        print *, 'leap year', iyear
       else
        ndaypm(2)=28
       endif
     do jstat=1,instat
!       print *,' jstat no of y ',jstat,INOFYEARS(jstat)

          imonth=jmonth
          loselect=.false.
       if(iyear.ge.iyearfirst .and. iyear.le.iyearlast)  then 
          if(imonthlast.ge.imonthfirst) then                         
            if(imonth.ge.imonthfirst .and. imonth.le.imonthlast) loselect=.true.
          else
            if(imonth.ge.imonthfirst .or. imonth .le. imonthlast) loselect=.true.
          endif
       endif

      if(loselect) then
        write (6,'('' n obs per day in the month '',A6,2I7,I3)')     &
                          YSTAT(jstat),jyear,iyear,jmonth
        write (6,'(32I3)') (INOBS_PDAY(jstat,icurryear,jmonth,jday),jday=1,ndaypm(jmonth)) 
     endif

     enddo
     enddo
     enddo
! end extra diagnostics

! Produce synoptic files per 3 hours in Harmonie format

!        loop over years
       print *, ' bef y loop ', npyearmax,jstat
            iyearcount=0
YEAR_LOOP:  Do jiyear= iyearfirst,iyearlast
            iyearcount=iyearcount+1
           print *,' jyear ll', jiyear,IYEARPOINT(jiyear)
            if(iyearcount.gt.npyearmax) stop 'npyearmax'
!
!
!       leap year
       iyear=jiyear
       if(mod(iyear,4).eq.0) &
       then
        ndaypm(2)=29
!        print *, 'leap year', iyear
       else
        ndaypm(2)=28
       endif
!
!     get observations and store
!
MONTH_LOOP:           Do jmonth=1,12

DATUM_LOOP:   Do jday=1,ndaypm(jmonth)


          print *, ' in prep wr ',jiyear,iyearcount,iyear,jmonth,jday



HOUR_LOOP:    Do jhour=0,21,3


!        make a file GPS/YYYYMMDDHH

         iyear=jiyear
         print *,' make a file ',jyear,iyear,jmonth,jday,jhour
         write(YOSTYYMMDD,'(''GPS/'',''GPS'',I4.4,3(I2.2))') &
         jiyear,jmonth,jday,jhour
         write(6,'(1X,A24)') YOSTYYMMDD
         Open(ioutsyn,file=YOSTYYMMDD)

!        loop over Stations
STATION_LOOP2:  Do jstat=1,instat
!       print *,' jstat ',jstat

! Extract and write those observation for on +- 1.5 hours term




! within one 3 hour slot loop

TERM_LOOP:    Do jhoursinterm=-1,1

! Take right year only year
              iycurryear=jiyear
              iyearstart=jiyear 
              iyear=jiyear
              ihour=jhour+jhoursinterm
              if(ihour.lt.0) then
                 ihour=ihour+24
                 ijuldate=julian_date(jiyear,jmonth,jday)
                 ijuldatem=ijuldate-1
                 call get_ymd(ijuldatem,iyearstart,imonthstart,idaystart)
                 iyear=iyearstart
!                 print *,'jul date', ijuldate,ijuldatem,iyearstart,jmonth,jday, &
!                                     iyearstart,imonthstart,idaystart,ihour
                 if(iyearstart.lt.1) then
                   print *,' first year don t go back',iyearstart
                    CYCLE HOUR_LOOP
                 endif
              
              else
                 iyearstart=iyear
                 imonthstart=jmonth
                 idaystart=jday
              endif
MIN_LOOP:    Do jinhour=1,2

          write(12,'(1X,6I4,2I3)') &
            jstat,iyearstart,imonthstart,idaystart,ihour,jinhour, &
          IDATA(jstat,iyearstart,imonthstart,idaystart,ihour,jinhour)&
          ,IDATA(jstat,iyearstart,imonthstart,idaystart,ihour,jinhour)

       iyearaddr=IYEARPOINT(iyearstart)

       IF(IDATA(jstat,iyearaddr,imonthstart,idaystart,ihour,jinhour).EQ.1) &
       THEN
       
! write out if data

        ztotdel=ZTD(jstat,iyearaddr,imonthstart,idaystart,ihour,jinhour) 
        zstdev=ZSTD(jstat,iyearaddr,imonthstart,idaystart,ihour,jinhour) 


!      output file in EGVAP format for assimilation 
      zwetdel=0.; ziwv=0.; zsigwv=0.; zprex=0. ; rjul=0.; isec=0
!      only 0 min after hour or 30 minutes
      if(jinhour.eq.1) then 
        imin=0
      else
        imin=30
      endif
!      units in m
        ztotdel=ztotdel*0.001
        zstdev=zstdev*0.001
!      appende processing "center"
        YOLONGST=YSTAT(JSTAT)//'EPNX'

      write(ioutsyn,45)  &
       YOLONGST,ZLAT(JSTAT),ZLON(JSTAT),ZHEIGHT(JSTAT), &
       iyear,imonthstart,idaystart,ihour,imin,isec, &
       rjul,ztotdel,zwetdel,zstdev,ziwv,zsigwv,zpres


   45 FORMAT(A8,1x,F7.3,&
     &1x,F7.3,1x,F8.3,1x,I4,1x,I2,&
     &1x,I2,1x,I2,1x,I2,1x,I2,&
     &1x,F4.1,1x,F6.3,1x,F6.3,&
     &1x,F4.2,1x,F4.1,1x,F3.1,1x,F6.1)

    ENDIF

enddo MIN_LOOP
enddo TERM_LOOP
enddo STATION_LOOP2
     CLOSE(ioutsyn)
enddo HOUR_LOOP
       print *,' end DATUM_LOOP ',jyear,jmonth,jday
enddo DATUM_LOOP
enddo MONTH_LOOP
enddo YEAR_LOOP




       stop ' Completed '

       end


