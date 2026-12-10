import React, {useEffect, useRef, useState} from 'react';
import {VStack, HStack, Layout, LayoutContent} from '@astryxdesign/core/Layout';
import {Text, Heading} from '@astryxdesign/core/Text';
import {Grid} from '@astryxdesign/core/Grid';
import {Button} from '@astryxdesign/core/Button';
import {ProgressBar} from '@astryxdesign/core/ProgressBar';
import {TextInput} from '@astryxdesign/core/TextInput';
import {Divider} from '@astryxdesign/core/Divider';
import {Link} from '@astryxdesign/core/Link';

const isAndroidApp = navigator.userAgent.includes('DeskPanelAndroid/');

const panel = {background:'var(--color-background-surface)', borderRadius:'var(--radius-container)', minWidth:0};
const fmt = (n: number | undefined, digits=0) => typeof n === 'number' ? n.toLocaleString('ru-RU', {maximumFractionDigits:digits}) : '—';
const gb = (n: number) => fmt(n / 1024**3, 1);
const rate = (n: number) => n >= 1024**2 ? `${fmt(n/1024**2,1)} МБ/с` : `${fmt(n/1024,0)} КБ/с`;
const clock = (date: Date) => date.toLocaleTimeString('ru-RU', {hour:'2-digit',minute:'2-digit'});
const eventDate = (s:string) => new Date(s.length===10 ? `${s}T00:00:00` : s);
const updated = (value: any) => value?.updated_at ? `Обновлено ${clock(new Date(value.updated_at))}` : '';
const condition = (code: number) => code===0?'Ясно':code<=3?'Облачно':code<=48?'Туман':code<=57?'Морось':code<=67?'Дождь':code<=77?'Снег':code<=82?'Ливень':code<=86?'Снегопад':'Гроза';
async function api(path: string, body?: any) {
  const response = await fetch(path, {cache:'no-store', ...(body ? {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)} : {}), signal:AbortSignal.timeout(12000)});
  const value = await response.json();
  if (!response.ok) throw new Error(value.error || `Ошибка ${response.status}`);
  return value;
}
function Notice({value, empty}: {value:any, empty:string}) {
  if (value?.status==='ok') return null;
  return <Text color="secondary">{value?.status==='loading' ? 'Обновление…' : value?.error || empty}{value?.status==='error' && value?.updated_at ? ` · ${updated(value)}. Показаны последние данные.` : ''}</Text>;
}
function Meter({label, value, detail}: {label:string,value:number,detail?:string}) {
  return <VStack gap={1} style={{minWidth:0}}>
    <HStack hAlign="between" vAlign="center"><Text color="secondary">{label}</Text><Text weight="semibold" hasTabularNumbers>{fmt(value)}%</Text></HStack>
    <ProgressBar label={label} value={value || 0} isLabelHidden variant={value>90 ? 'warning':'accent'}/>
    {detail && <Text type="supporting" color="secondary">{detail}</Text>}
  </VStack>;
}
function Setup({close}: {close:()=>void}) {
  const [links,setLinks] = useState<string[]>([]);
  const [city,setCity] = useState('');
  const [account,setAccount] = useState('');
  const [password,setPassword] = useState('');
  const [message,setMessage] = useState('');
  const [busy,setBusy] = useState(false);
  useEffect(()=>{
    Promise.all([api('/api/pairing'),api('/api/settings')]).then(([pair, config])=>{
      setLinks(pair.links); setAccount(config.apple_account || '');
      setMessage(config.location ? `Погода: ${config.location.name}`:'Укажите город для погоды.');
    }).catch(e=>setMessage(e.message));
  },[]);
  async function save(disconnect=false) {
    setBusy(true); setMessage('Сохранение…');
    try {
      const result = await api('/api/settings', {city, apple_account:account, password, disconnect_calendar:disconnect});
      setPassword(''); if(disconnect) setAccount('');
      setMessage(`Сохранено.${result.location ? ' Погода: '+result.location.name+'.':''} Дождитесь обновления на панели.`);
    } catch(e:any) {setMessage(e.message);} finally {setBusy(false);}
  }
  return <VStack gap={6} maxWidth="52rem" style={{marginInline:'auto'}}>
    <HStack hAlign="between" vAlign="center"><Heading level={2}>Подключение DeskPanel</Heading><Button label="К панели" onClick={close}/></HStack>
    <Grid columns={{minWidth:280,max:2}} gap={6}>
      <VStack gap={4}>
        <Heading level={3}>Телефон</Heading>
        <Text>Подключите realme к той же сети Wi-Fi, что и ПК. Отсканируйте QR-код камерой телефона и откройте ссылку в Chrome.</Text>
        <VStack hAlign="start"><img src="/api/qr" alt="QR-код подключения телефона" style={{width:'var(--desk-qr-size)',maxWidth:'100%',borderRadius:'var(--radius-element)'}}/></VStack>
        {links.map((url,i)=><Link key={url} href={url}>Открыть панель · адрес {i+1}: {new URL(url).hostname}</Link>)}
        <Link href="/DeskPanel.apk" download>Скачать Android-приложение</Link>
        <Text color="secondary">Если адрес не открывается, разрешите Python доступ к частной сети в брандмауэре Windows. Другие адреса выше могут относиться к VPN.</Text>
      </VStack>
      <VStack gap={4}>
        <Heading level={3}>Погода и iCloud</Heading>
        <TextInput label="Город для погоды" value={city} onChange={setCity} placeholder="Введите город" description="После сохранения проверьте найденный город ниже."/>
        <TextInput label="Apple Account" type="email" value={account} onChange={setAccount} autoComplete="username"/>
        <TextInput label="Пароль приложения Apple" type="password" value={password} onChange={setPassword} autoComplete="new-password" description="При повторном сохранении оставьте поле пустым, чтобы сохранить текущий пароль."/>
        <Link href="https://account.apple.com/" isExternalLink>Создать пароль приложения Apple</Link>
        <Text color="secondary">Пароль хранится в диспетчере учётных данных Windows. Календарь доступен приложению только для чтения. Настройка выполняется на ПК.</Text>
        <HStack gap={2} wrap="wrap"><Button label="Сохранить" variant="primary" isLoading={busy} onClick={()=>save()}/><Button label="Отключить iCloud" isDisabled={busy || !account} onClick={()=>save(true)}/></HStack>
        <VStack role="status"><Text>{message}</Text></VStack>
      </VStack>
    </Grid>
  </VStack>;
}
export default function Dashboard() {
  const [data,setData] = useState<any>(null);
  const [error,setError] = useState('');
  const [connected,setConnected] = useState(false);
  const [now,setNow] = useState(new Date());
  const [setup,setSetup] = useState(location.pathname==='/setup');
  const [night,setNight] = useState(localStorage.getItem('desk-night')==='1');
  const [screenMessage,setScreenMessage] = useState('');
  const [details,setDetails] = useState(false);
  const wantsWake = useRef(false);
  const wake = useRef<any>(null);
  useEffect(()=>{
    let active=true;
    let timer:any;
    async function poll() {
      try {
        const value = await api('/api/state');
        if(active) {setData(value);setConnected(true);setError('');}
      } catch(e:any) {if(active) {setConnected(false);setError(e.message);}}
      if(active) timer=setTimeout(poll,2000);
    }
    async function start() {
      try {
        let key = new URLSearchParams(location.hash.slice(1)).get('key');
        history.replaceState(null,'',location.pathname);
        if(!key && ['localhost','127.0.0.1'].includes(location.hostname)) {
          const pair = await api('/api/pairing');
          if(pair.links[0]) key = new URLSearchParams(new URL(pair.links[0]).hash.slice(1)).get('key');
        }
        if(key) await api('/api/pair',{key});
        await poll();
      } catch(e:any) {if(active) setError(e.message);}
    }
    start();
    const ticks = setInterval(()=>setNow(new Date()),1000);
    return ()=>{active=false;clearTimeout(timer);clearInterval(ticks);};
  },[]);
  useEffect(()=>{
    const resume = async()=>{
      if(document.visibilityState==='visible' && wantsWake.current && (navigator as any).wakeLock) {
        try {wake.current=await (navigator as any).wakeLock.request('screen');} catch {}
      }
    };
    document.addEventListener('visibilitychange',resume);
    return ()=>document.removeEventListener('visibilitychange',resume);
  },[]);
  async function fullscreen() {
    try {
      if(!document.fullscreenElement) await document.documentElement.requestFullscreen();
      wantsWake.current=true;
      if((navigator as any).wakeLock) {
        wake.current=await (navigator as any).wakeLock.request('screen');
        setScreenMessage('Экран будет включён, пока панель открыта.');
      } else setScreenMessage('Чтобы экран не гас, увеличьте время отключения экрана в настройках телефона.');
    } catch {setScreenMessage('Полноэкранный режим недоступен. Откройте панель в Chrome.');}
  }
  async function openAndroidApp() {
    try {const value=await api('/api/android-link'); location.href=value.url;}
    catch(e:any) {setScreenMessage(e.message);}
  }
  function toggleNight() {setNight(v=>{localStorage.setItem('desk-night',v?'0':'1');return !v;});}
  const pc=data?.pc, weather=data?.weather, cal=data?.calendar, quota=data?.codex;
  const isStale = !connected || (pc?.updated_at && now.getTime()-Date.parse(pc.updated_at)>15000);
  const staleQuota = quota?.updated_at && now.getTime()-Date.parse(quota.updated_at)>180000;
  const events=(cal?.items || []).filter((e:any)=>!e.end || eventDate(e.end).getTime()>now.getTime());
  return <VStack minHeight="100dvh" style={{background:'var(--color-background-body)',color:'var(--color-text-primary)',filter:night?'brightness(.55)':'none'}}>
    <Layout height="auto" content={<LayoutContent role="main" padding={6} isScrollable={false}>
      {setup && data?.local ? <Setup close={()=>setSetup(false)}/> :
      <VStack gap={6}>
        <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
          <Text weight="semibold">DeskPanel <Text color="secondary">/ {pc?.name || 'Рабочий стол'}</Text></Text>
          <HStack gap={2} vAlign="center" wrap="wrap">
            <Text type="supporting" color="secondary">{isStale?'Нет свежих данных ПК':'ПК на связи'}</Text>
            <Button label={night?'Ярче':'Темнее'} size="sm" variant="ghost" onClick={toggleNight}/>
            {isAndroidApp ? <Button label="Приложение" size="sm" variant="ghost" onClick={()=>{location.href='deskpanel://settings';}}/> : <Button label="Весь экран" size="sm" variant="ghost" onClick={fullscreen}/>}
            {!isAndroidApp && data && !data.local && <Button label="Открыть приложение" size="sm" variant="ghost" onClick={openAndroidApp}/>}
            {data?.local && <Button label="Настройки" size="sm" variant="ghost" onClick={()=>setSetup(true)}/>}
          </HStack>
        </HStack>
        {error && <VStack role="alert"><Text>{data ? 'Связь с ПК потеряна. Показаны последние данные. Переподключение…' : error}</Text></VStack>}
        {screenMessage && <HStack gap={2} vAlign="center"><Text color="secondary">{screenMessage}</Text><Button label="Скрыть" size="sm" variant="ghost" onClick={()=>setScreenMessage('')}/></HStack>}
        <Grid columns={{minWidth:240,max:3}} gap={4}>
          <VStack gap={4}>
              <VStack gap={1}><Text type="display-1" hasTabularNumbers>{clock(now)}</Text><Text color="secondary">{now.toLocaleDateString('ru-RU',{day:'numeric',month:'long',weekday:'long'})}</Text></VStack>
              <VStack gap={1} style={{minWidth:0}}>
                {weather?.current ? <><Text type="display-3">{fmt(weather.current.temperature_2m)}°</Text><Text>{condition(weather.current.weather_code)}</Text><Text type="supporting" color="secondary">По ощущению {fmt(weather.current.apparent_temperature)}°</Text><Text type="supporting" color="secondary">Ветер {fmt(weather.current.wind_speed_10m,1)} м/с</Text><Text type="supporting" color="secondary" maxLines={2}>{weather.location}</Text></> : <Text color="secondary">Погода</Text>}
                <Notice value={weather} empty="Укажите город в настройках на ПК"/>
              </VStack>
          </VStack>
            <VStack gap={3} padding={4} style={panel}>
              <HStack hAlign="between" vAlign="center"><Heading level={4}>Компьютер</Heading><Button label={details?'Свернуть':'Подробнее'} variant="ghost" size="sm" onClick={()=>setDetails(!details)}/></HStack>
              <Grid columns={2} gap={4}><Meter label="Процессор" value={pc?.cpu} detail={pc?.cores ? `${pc.cores.length} логических процессоров`:undefined}/><Meter label="Память" value={pc?.memory?.percent} detail={pc?.memory ? `${gb(pc.memory.used)} / ${gb(pc.memory.total)} ГБ`:undefined}/></Grid>
              {data?.gpu?.items?.map((g:any)=><Meter key={g.name} label={g.name} value={g.percent} detail={g.temperature!=null ? `${fmt(g.temperature)} °C`:undefined}/>)}
              {details && <><Text color="secondary">{data?.gpu?.error || ''}</Text><Text color="secondary">Температура процессора: датчик не подключён</Text>{pc?.network && <Text>Сеть ↓ {rate(pc.network.receive)} · ↑ {rate(pc.network.send)}</Text>}{pc?.disk_io?.map((d:any)=><Text key={d.name}>{d.name}: чтение {rate(d.read)} · запись {rate(d.write)}</Text>)}{pc?.cores && <Text color="secondary">Загрузка по ядрам: {pc.cores.map((v:number)=>`${fmt(v)}%`).join(' / ')}</Text>}{!isAndroidApp && <Link href="/DeskPanel.apk" download>Скачать Android-приложение</Link>}</>}
              <Divider/>
              {(pc?.disks || []).map((disk:any)=><Meter key={disk.name} label={disk.name} value={disk.percent} detail={`Свободно ${gb(disk.free)} из ${gb(disk.total)} ГБ`}/>)}
              <Notice value={pc} empty="Ожидание показателей Windows…"/>
            </VStack>
          <VStack gap={4}>
            <VStack gap={3} padding={4} style={panel}>
              <HStack hAlign="between"><Heading level={4}>Codex</Heading><Text color="secondary">Осталось</Text></HStack>
              {(quota?.buckets || []).map((bucket:any)=><VStack key={bucket.id} gap={3}>
                {quota.buckets.length>1 && <Text color="secondary">{bucket.name}</Text>}
                <Grid columns={2} gap={4}>{bucket.windows.map((w:any,i:number)=><VStack gap={1} key={i}><Meter label={w.minutes ? w.minutes>=1440 ? `${fmt(w.minutes/1440,1)} дн.` : `${fmt(w.minutes/60,1)} ч.` : `Период ${i+1}`} value={w.remaining}/><Text type="supporting" color="secondary">{w.resets_at ? `Сброс ${new Date(w.resets_at*1000).toLocaleString('ru-RU',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'})}`:'Время сброса не предоставлено'}</Text></VStack>)}</Grid>
              </VStack>)}
              <Notice value={quota} empty="Ожидание лимитов Codex…"/>
              <Text type="supporting" color="secondary">{staleQuota ? 'Данные устарели. ' : ''}{updated(quota)}</Text>
            </VStack>
            <VStack gap={3} padding={4} tabIndex={0} aria-label="События iCloud" style={{...panel,maxHeight:details?'none':'var(--desk-agenda-height)',overflowY:'auto'}}>
              <HStack hAlign="between"><Heading level={4}>Ближайшее</Heading><Text color="secondary">iCloud · 7 дней</Text></HStack>
              <Notice value={cal} empty="Подключите iCloud в настройках на ПК"/>
              {cal?.status==='ok' && !events.length && <Text color="secondary">На ближайшую неделю событий нет</Text>}
              {events.slice(0,details?40:3).map((event:any,i:number)=>{const start=eventDate(event.start);return <HStack key={`${event.start}-${i}`} gap={3} vAlign="start"><VStack gap={0} style={{minWidth:'var(--desk-agenda-time-width)'}}><Text weight="semibold">{event.all_day?'Весь день':clock(start)}</Text><Text type="supporting" color="secondary">{start.toLocaleDateString('ru-RU',{day:'numeric',month:'short'})}</Text></VStack><VStack gap={0} style={{minWidth:0}}><Text weight="medium" maxLines={2}>{event.title}</Text><Text type="supporting" color="secondary" maxLines={1}>{event.calendar}</Text></VStack></HStack>;})}
              {events.length>3 && !details && <Button label={`Ещё событий: ${events.length-3}`} variant="ghost" size="sm" onClick={()=>setDetails(true)}/>}
            </VStack>
          </VStack>
        </Grid>
        <HStack hAlign="between" gap={2} wrap="wrap"><Text type="supporting" color="secondary">{isStale ? 'Проверьте программу на ПК и Wi-Fi' : 'Обновление ПК каждые 2 секунды'}</Text><Link href="https://open-meteo.com/" target="_blank" rel="noreferrer" size="sm">Погода: Open-Meteo</Link></HStack>
      </VStack>}
    </LayoutContent>}/>
  </VStack>;
}
