# Gate 6 — 20 queries on v6_1_conservative

## Q01 (lookup) — Con quali nomi è chiamato APT28 nel corpus e da quanti editori/report?
rows: 1, 155 ms

- entity=APT28; reports=45; publishers=41; publisher_sample=['US-CERT', 'www.trendmicro.com', 'www.anomali.com', 'RSA', 'SentinelOne', 'Quointelligence', 'Hackmageddon', 'BlackBerry', 'Treadstone 71', 'Microsoft', 'MalwareBytes', 'Medium', 'SWISSCOM', 'Mandiant', 'Group-IB']

## Q02 (identity) — Quali decisioni di identità riguardano PlugX (fusioni possibili e separazioni attive)?
rows: 25, 243 ms

- name=plugx; decision=DISTINCT_FROM; other=/49890878; stage=guard; score=1.0
- name=plugx; decision=DISTINCT_FROM; other=arcomrat8; stage=guard; score=1.0
- name=remote access trojan plugx; decision=DISTINCT_FROM; other=backdoor :win32/plugx .a; stage=guard; score=1.0
- name=remote access trojan plugx; decision=DISTINCT_FROM; other=backdoor backdoor.plugx.28; stage=guard; score=1.0
- name=remote access trojan plugx; decision=DISTINCT_FROM; other=backdoor.plugx.100; stage=guard; score=1.0
- name=plugx; decision=DISTINCT_FROM; other=backdoor.plugx.100; stage=guard; score=1.0
- name=plugx; decision=DISTINCT_FROM; other=backdoor.plugx.26; stage=guard; score=1.0
- name=plugx; decision=DISTINCT_FROM; other=backdoor.plugx.26 loader; stage=guard; score=1.0
- name=remote access trojan plugx; decision=DISTINCT_FROM; other=backdoor.plugx.27; stage=guard; score=1.0
- name=plugx; decision=DISTINCT_FROM; other=backdoor.plugx.27; stage=guard; score=1.0

## Q03 (ioc) — Quali report ed editori citano CVE-2017-11882 e quali attori compaiono negli stessi report?
rows: 17, 167 ms

- report=CM:c38fc4d7de7c5546e9395c0399ea02441da355b2; publisher=RSA; date=2018-02-13; title=Lotus Blossom Continues ASEAN Targeting; actors_in_report=['OceanLotus', 'Palo Alto Unit 42', 'Industry researchers', 'Association of Southeast Asian Nations (ASEAN) countries']
- report=CM:af6cf2581e3ae03234ddda2ad04cc1065498279e; publisher=Fortinet; date=2018-07-08; title=Hussarini – Targeted Cyber Attack in the Philippines; actors_in_report=[]
- report=CM:ab329ec81cc6bbc20a38b69ae91c1327a390ecd5; publisher=Group-IB; date=2018-09-04; title=Silence: Moving into the darkside; actors_in_report=['Carbanak', 'APT28', 'hackers', 'APT28 group', 'Buhtrap', 'MoneyTaker', 'Cobalt', 'bank employees']
- report=CM:4bb6d80c828654e3bff8610397c39d440371cbf3; publisher=Marco Ramilli; date=2018-10-17; title=MartyMcFly Malware: Targeting Naval Industry; actors_in_report=[]
- report=CM:d6591e1135863c0b593212b46cd3886c79431371; publisher=Hackmageddon; date=2019-01-15; title=2018: A Year of Cyber Attacks; actors_in_report=['Deep Panda', 'FIN7', 'attackers', 'Lazarus Group', 'Emissary Panda', 'APT28', 'FANCY BEAR', 'APT10']
- report=CM:b8827637dc77db1c5fbe8b5f83ca0e517cfe6742; publisher=Anomali; date=2019-02-05; title=Analyzing Digital Quartermasters in Asia – Do Chinese and Indian APTs Have a Shared Supply Chain?; actors_in_report=['Mustang Panda', 'Icefog', 'Sidewinder APT', 'APT40', 'Naikon', 'Panda', 'Sidewinder', 'Dagger Panda']
- report=CM:ebffba8a872949b48dfccc012ab5ddb43e72ec32; publisher=ThreatRecon; date=2019-04-30; title=SectorB06 using Mongolian language in lure document; actors_in_report=['SectorB06']
- report=CM:1d2a2587e69517b4af1af2aca67f3048e624583c; publisher=Bitdefender; date=2019-06-04; title=An APT Blueprint: Gaining New Visibility into Financial Threats; actors_in_report=['Carbanak', 'attackers', 'attacker', 'criminal group', 'Carbanak group', 'Advanced Persistent Threat (APT)', 'Carbanak cyber-criminal gang', 'APT-style cybercriminal group']
- report=CM:b2d41d9df27085f0362d6ce402bd438191e44611; publisher=Anomali; date=2019-07-03; title=Multiple Chinese Threat Groups Exploiting CVE-2018-0798 Equation Editor Vulnerability Since Late 2018; actors_in_report=['Emissary Panda', 'Chinese cyber espionage actors', 'Naikon', 'Rancor', 'Rancor group', 'Chinese threat groups', 'multiple Chinese threat actors', 'multiple Chinese threat groups']
- report=CM:bb4b9c2d558621a3feee2b00f4edcec0448646ed; publisher=Group-IB; date=2019-08-21; title=Silence 2.0; actors_in_report=['APT groups', 'TA505', 'Silence', 'TA505 group', 'Silence 2.0', 'six Ukrainian citizens', 'malicious email campaign', 'Silence criminal group']

## Q04 (one_hop_cross_report_view) — Vista unificata su APT28: cosa fa e verso chi, con gli editori che sostengono ogni fatto
rows: 15, 119 ms

- target=FANCY BEAR; kind=ACTOR; predicate=alias_of; reports=4; publishers=['Palo Alto', 'SWISSCOM', 'SentinelOne', 'RSA']
  - evidence [Palo Alto 09/26/2016]: The Sofacy group, also known as APT28, Pawn Storm, Fancy Bear, and Sednit, continues to add to the variety of

- target=NATO; kind=OTHER; predicate=targets; reports=2; publishers=['Booz Allen', 'Quointelligence']
  - evidence [Booz Allen 11/03/2016]: Jim Finkle, “Russian hackers target NATO, Ukraine and others: iSight,” Reuters, October 14, 2014, accessed July 14, 2016, 

- target=Pawn Storm; kind=ACTOR; predicate=alias_of; reports=2; publishers=['Trend Micro', 'RSA']
  - evidence [Trend Micro 2024-01-31]: Pawn Storm (also known as APT28 and Forest Blizzard) is an advanced

- target=Zebrocy; kind=MALWARE; predicate=uses; reports=2; publishers=['360', 'Quointelligence']
  - evidence [360 2019-01-09]: APT28组织在下半年继续使用其Zebrocy恶意载荷对全球范围的政府、军队、外交领域的目标人员和机构实施网
间谍活动。
Zebrocy是APT28专用的攻击工具集，主要目的是用作侦察(收集上传系统信息和截屏)和部署下一阶段的攻击载荷

- target=80.255.12[.]237; kind=IOC_IPV4; predicate=attributed_to; reports=1; publishers=['Citizen Lab']
  - evidence [Citizen Lab 05/25/2017]: During the campaign in March 2016, this domain was hosted at IP address 80.255.12[.]237
Publications from numerous private industry groups attribute 89.32.40[.]238 and
80.255.12[.]237 (as well as related domains) to APT28. While we are able to point 
- target=89.32.40[.]238; kind=IOC_IPV4; predicate=attributed_to; reports=1; publishers=['Citizen Lab']
  - evidence [Citizen Lab 05/25/2017]: Publications from numerous private industry groups attribute 89.32.40[.]238 and
80.255.12[.]237 (as well as related domains) to APT28. While we are able to point out that

- target=Adobe Flash; kind=OTHER; predicate=exploits; reports=1; publishers=['NATO']
  - evidence [NATO 08/03/2015]: vulnerabilities. For example, in early 2015, APT28 likely exploited two zero-day vul­
nerabilities in Adobe Flash and Microsoft Windows in an attack against a govern­

- target=Aspen Institute Germany; kind=OTHER; predicate=targets; reports=1; publishers=['ThaiCERT']
  - evidence [ThaiCERT 06/19/2019]: phishing attacks from APT28, aimed at employees of the German 
Marshall Fund, Aspen Institute Germany, and the German Council on 

- target=CORESHELL; kind=MALWARE; predicate=use in by; reports=1; publishers=['ICIT']
  - evidence [ICIT 02/08/2016]: and OnionDuke. The platform also contains the CORESHELL and CHOPSTICK modules made 
popular in the Russian state-sponsored APT28 attacks. CORESHELL is a second stage backdoor 

- target=CVE-2023-38831 vulnerability; kind=OTHER; predicate=exploits; reports=1; publishers=['HKUK']
  - evidence [HKUK 2023-11-14]: attributed to Sednit APT exploiting the CVE-2023-38831 vulnerability in


## Q05 (one_hop) — Chi sfrutta CVE-2017-11882?
rows: 9, 95 ms

- who=payload; kind=OTHER; predicate=exploits; assertions=1; reports=1
  - evidence [Marco Ramilli 2018-10-17]: It’s not hard to see what the payload does (CVE-2017-11882 ), but if you run it on a dynamic
engine you would probably have more chances to prove it. The Payload exploits CVE-2017-

- who=RTF file; kind=OTHER; predicate=exploits; assertions=1; reports=1
  - evidence [Anomali 2019-02-05]: successful exploitation of CVE-2017-11882 in which the opened RTF file downloads and executes HTA files on the victim’s machine . Primarily

- who=weaponized document; kind=OTHER; predicate=leverage; assertions=1; reports=1
  - evidence [Hackmageddon 2019-01-15]: weaponized document leveraging 
the CVE-2017-0199 and 
CVE-2017-11882 exploits.

- who=Microsoft Ofﬁce’s Equation Editor; kind=OTHER; predicate=have vulnerability; assertions=1; reports=1
  - evidence [ThreatRecon 2019-04-30]: have been exploiting vulnerabilities in Microsoft Ofﬁce’s Equation Editor [1] which
Microsoft removed in January 2018 [2], which in this case seems to be a highly
obfuscated version of CVE-2017-11882. The malware we analyzed in this case are sent

- who=Equation Editor application; kind=OTHER; predicate=exploits; assertions=1; reports=1
  - evidence [CISCO 2022-05-11]: vulnerabilities. Once the victim opens the maldoc, the Equation Editor application is
automatically launched to run the embedded objects containing the shellcode to exploit
known vulnerabilities described by CVE-2017-11882, CVE-2018-0798 and CVE-2018
- who=MS Word document; kind=OTHER; predicate=exploits; assertions=1; reports=1
  - evidence [RSA 2018-02-13]: Upon opening of the MS Word document, our embedded file exploits CVE-2017-11882 to drop a

- who=ADVOCATE.docx; kind=FILE_NAME; predicate=exploits; assertions=1; reports=1
  - evidence [WeiXin 2020-01-01]: ADVOCATE.docx 利⽤远程模板注⼊技术加载含有漏洞的CVE-2017-11882漏洞RTF⽂档，使⽤的

- who=Microsoft Office Equation Editor vulnerabilities; kind=OTHER; predicate=includes; assertions=1; reports=1
  - evidence [Nao-Sec 2021-01-04]: the Microsoft Office Equation Editor vulnerabilities (CVE-2017-11882, CVE-2018-0798, CVE-

- who=Microsoft Equation Editor; kind=OTHER; predicate=includes; assertions=1; reports=1
  - evidence [MalwareBytes 2020-04-07]: related to Microsoft Equation Editor. (CVE-2017-11882, 


## Q06 (one_hop) — Chi o cosa prende di mira APT29?
rows: 15, 103 ms

- target=Azerbaijan; kind=OTHER; predicate=targets; reports=1
  - evidence [HKUK 2023-11-14]: In this report, we unveil a sophisticated cyberattack orchestrated by APT29, an
advanced persistent threat group linked to Russia's Foreign Intelligence Service (SVR).
The targets of this attack spanned multiple European nations, including Azerbaijan
- target=IT service providers; kind=OTHER; predicate=have historically targeted; reports=1
  - evidence [Microsoft 2021-05-27]: NOBELIUM has historically targeted government organizations, non-government organizations (NGOs), think tanks, military, IT
service providers, health technology and research, and telecommunications providers. With this latest attack, NOBELIUM attempt
- target=Labour Party; kind=OTHER; predicate=targets; reports=1
  - evidence [ThaiCERT 06/19/2019]: Foreign Affairs, and the Labour Party. The acts were attributed to 
Cozy Bear, whose targets included the Norwegian Radiation 

- target=Ministry of Defense; kind=OTHER; predicate=targets; reports=1
  - evidence [ThaiCERT 06/19/2019]: accounts of nine individuals in the Ministry of Defense, Ministry of 
Foreign Affairs, and the Labour Party. The acts were attributed to 
Cozy Bear, whose targets included the Norwegian Radiation 

- target=Ministry of Foreign Affairs; kind=OTHER; predicate=targets; reports=1
  - evidence [ThaiCERT 06/19/2019]: accounts of nine individuals in the Ministry of Defense, Ministry of 
Foreign Affairs, and the Labour Party. The acts were attributed to 
Cozy Bear, whose targets included the Norwegian Radiation 

- target=NV.html; kind=FILE_NAME; predicate=targets; reports=1
  - evidence [Microsoft 2021-05-28]: to targets of NOBELIUM by way of an attachment to spear-phishing emails.
The HTML <body> section of NV.html contains four notable components:

- target=Norwegian Radiation Protection Authority; kind=OTHER; predicate=targets; reports=1
  - evidence [ThaiCERT 06/19/2019]: Cozy Bear, whose targets included the Norwegian Radiation 
Protection Authority, PST section chief Arne Christian Haugstøyl, and 

- target=PST section chief Arne Christian Haugstøyl; kind=OTHER; predicate=targets; reports=1
  - evidence [ThaiCERT 06/19/2019]: Cozy Bear, whose targets included the Norwegian Radiation 
Protection Authority, PST section chief Arne Christian Haugstøyl, and 

- target=Russian state interests; kind=OTHER; predicate=targets; reports=1
  - evidence [NATO 08/03/2015]: 3.1 APT29’s Targets: Consistent with Russian State Interests 
APT29 typically targets entities to steal information that is closely linked to Rus­
sian geopolitical interests and priorities. The group’s recent operations suggest it 
is particularly f
- target=SangFor devices; kind=OTHER; predicate=targets; reports=1
  - evidence [NCSC 2020-07-16]: It is likely that SoreFang targets SangFor devices. Industry reporting indicates that 
other actors, reportedly including ‘DarkHotel’, have also targeted SangFor devices. 
Therefore, not all SangFor exploitation activity relates to targeting by APT29

## Q07 (one_hop) — Quali attori sono collegati a PlugX e con quale relazione?
rows: 15, 22 ms

- actor=Mustang Panda; predicate=uses; actor_is_subject=True; reports=5
  - evidence [Dell 2019-12-29]: BRONZE PRESIDENT has demonstrated intent to steal data from organizations using tools such
as Cobalt Strike, PlugX, ORat, and RCSession. The concurrent use of so many tools during a

- actor=Mustang Panda; predicate=deploys; actor_is_subject=True; reports=3
  - evidence [Dell 2019-12-29]: network protocols. BRONZE PRESIDENT installs PlugX using DLL side-loading. In June

- actor=APT 10; predicate=uses; actor_is_subject=True; reports=1
  - evidence [Medium 2019-01-07]: technologies. APT 10 has over 1,300 unique domains registered to this CNE campaign
and is known to use the QuasarRAT, PlugX, and RedLeaves malware among many

- actor=APT10; predicate=shift to; actor_is_subject=True; reports=1
  - evidence [PWC 04/03/2017]: This section details changes made to APT10 tools, techniques 
and procedures (TTPs) post-2014, following its shift from 
Poison Ivy to PlugX. These TTPs have been identified as part 

- actor=APT10; predicate=uses; actor_is_subject=True; reports=1
  - evidence [PWC 04/03/2017]: APT10 withdrew from direct targeting using Poison Ivy in 
2013 and conducted its first known retooling operation, 
upgrading its capabilities and replatforming to use PlugX. It is 

- actor=APT10; predicate=attributed_to; actor_is_subject=False; reports=1
  - evidence [PWC 04/03/2017]: the far right are the older APT10 domains referenced in 
previous reporting.
Figure 11: Infrastructure graph linking early PlugX domains to recent ChChes domains

- actor=AURORA PANDA; predicate=have been observed using; actor_is_subject=False; reports=1
  - evidence [CrowdStrike 2015-02-10]: months of 2014 CrowdStrike has investigated several instances of PlugX 
activity consistent with the HURRICANE PANDA and PALE PANDA 
adversaries. Other China-based adversaries observed using PlugX in their 
operations include AURORA PANDA, NIGHTSHADE
- actor=Asian APT groups; predicate=popular among; actor_is_subject=True; reports=1
  - evidence [Kaspersky 2023-11-09]: The backdoor known as PlugX, which is popular among Asian APT groups, also uses the HTTP protocol to 

- actor=China-based adversaries; predicate=uses; actor_is_subject=True; reports=1
  - evidence [CrowdStrike 2015-02-10]: PlugX was by far the most used malware variant for targeted activity 
during 2014. It proliferated greatly amongst China-based targeted intrusion 
adversaries and now appears to be the tool of choice for many. The 
malware has been around for years a
- actor=Chinese APT group Mustang Panda; predicate=uses; actor_is_subject=True; reports=1
  - evidence [BlackBerry 2022-10-06]: PlugX is a remote access tool (RAT) used by several threat groups. It is the malware of choice for the Chinese APT group Mustang Panda.


## Q08 (modality) — Quali relazioni su Winnti sono espresse con incertezza (hedged)?
rows: 0, 61 ms


## Q09 (aggregation) — Quali attori sono citati dal maggior numero di report ed editori?
rows: 10, 24 ms

- actor=threat actor; reports=89; publishers=69
- actor=attackers; reports=59; publishers=46
- actor=APT28; reports=45; publishers=41
- actor=Lazarus Group; reports=49; publishers=40
- actor=Mustang Panda; reports=48; publishers=39
- actor=Winnti; reports=45; publishers=36
- actor=Lazarus; reports=47; publishers=35
- actor=Emissary Panda; reports=36; publishers=33
- actor=attacker; reports=36; publishers=30
- actor=APT10; reports=30; publishers=27

## Q10 (temporal) — In quali anni compaiono i report su Emotet?
rows: 4, 255 ms

- year=2019; reports=4; publishers=['Marco Ramilli', 'Hackmageddon', 'Cyberason', 'ThaiCERT']
- year=2020; reports=7; publishers=['Intel471', 'MalwareBytes', 'Macnia Networks, TeamT5', 'lexfo', 'AGARI', 'CERT-FR']
- year=2023; reports=1; publishers=['Intrinsec']
- year=2026; reports=1; publishers=['www.ibm.com']

## Q11 (aggregation) — Quali fatti (relazioni) sono confermati da più report?
rows: 12, 73 ms

- subject=FANCY BEAR; predicate=alias_of; object=APT28; reports=6
  - evidence [root9b 05/10/2015]: Sofacy, Sednit, Sourface, APT-28, and a host of other 
names are all used to describe this particularly prolific 
and superbly talented group of Russian hackers, which 

- subject=Mustang Panda; predicate=uses; object=PlugX; reports=5
  - evidence [Dell 2019-12-29]: BRONZE PRESIDENT has demonstrated intent to steal data from organizations using tools such
as Cobalt Strike, PlugX, ORat, and RCSession. The concurrent use of so many tools during a

- subject=APT28; predicate=alias_of; object=FANCY BEAR; reports=4
  - evidence [Palo Alto 09/26/2016]: The Sofacy group, also known as APT28, Pawn Storm, Fancy Bear, and Sednit, continues to add to the variety of

- subject=BITTER; predicate=targets; object=Pakistan; reports=3
  - evidence [Forcepoint 10/26/2016]: Forcepoint Security Labs™ recently encountered a strain of attacks that appear to target
Pakistani nationals. We named the attack "BITTER" based on the network communication

- subject=Dragonfly; predicate=targets; object=energy sector; reports=3
  - evidence [Netresec 10/27/2014]: "Energetic Bear" and "Crouching Yeti". Dragonfly is an APT hacker group, who have been reported to
specifically target organizations in the energy sector as well as companies in other ICS sectors such as

- subject=Emissary Panda; predicate=uses; object=HYPERBRO; reports=3
  - evidence [Dell Secureworks 02/27/2019]: In addition to publicly available tools, BRONZE UNION has also used proprietary remote access tools such as SysUpdate
and HyperBro since 2016. Despite self-developed tools generally benefitting from lower detection rates than publicly

- subject=Group 123; predicate=alias_of; object=Lazarus Group; reports=3
  - evidence [Ahnlab 2018-05-03]: Red Eyes attack group is also known as Geumseong121, Group 123, ScarCruft, APT37, Reaper, and 

- subject=Lazarus Group; predicate=targets; object=South Korea; reports=3
  - evidence [Novetta 02/24/2016]: According to previous public research and reporting, the Lazarus Group has targeted a number of industry verticals over 
the years, including government, military, financial, media and entertainment, and critical infrastructure. These victims 
have l
- subject=Mustang Panda; predicate=uses; object=Cobalt Strike; reports=3
  - evidence [Dell 2019-12-29]: CTU researchers and Secureworks incident responders have observed BRONZE PRESIDENT
using the following tools, along with several custom batch scripts for locating and archiving
speciﬁc ﬁle types:
Cobalt Strike — This popular and commercially availabl
- subject=Mustang Panda; predicate=uses; object=Poison Ivy; reports=3
  - evidence [CrowdStrike 2018-06-15]: malware like Poison Ivy or PlugX.
Recently, Falcon Intelligence observed new activity from MUSTANG PANDA, using a


## Q12 (aggregation) — Quali CVE sono citate dal maggior numero di editori?
rows: 10, 100 ms

- cve=CVE-2012-0158; reports=28; publishers=24; first_year=2013
- cve=CVE-2017-11882; reports=17; publishers=14; first_year=2018
- cve=CVE-2017-0199; reports=10; publishers=9; first_year=2017
- cve=CVE-2018-0802; reports=10; publishers=9; first_year=2018
- cve=CVE-2018-0798; reports=7; publishers=7; first_year=2019
- cve=CVE-2014-4114; reports=7; publishers=6; first_year=2014
- cve=CVE-2014-1761; reports=6; publishers=6; first_year=2014
- cve=CVE-2015-5119; reports=5; publishers=5; first_year=2015
- cve=CVE-2010-3333; reports=5; publishers=5; first_year=2013
- cve=CVE-2016-4117; reports=5; publishers=5; first_year=2017

## Q13 (provenance) — Da quali frasi, report ed editori deriva la relazione tra APT28 e i malware che usa?
rows: 6, 28 ms

- malware=Zebrocy; predicate=uses; evidence=APT28组织在下半年继续使用其Zebrocy恶意载荷对全球范围的政府、军队、外交领域的目标人员和机构实施网
间谍活动。
Zebrocy是APT28专用的攻击工具集，主要目的是用作侦察(收集上传系统信息和截屏)和部署下一阶段的攻击载荷
; publisher=360; date=2019-01-09; assertion_id=CM:962b31ff9078b4fee4cc8c01a10526e988094227::chunk-00005::ENTITY_RELATION::R1
- malware=Zebrocy; predicate=is used by; evidence=Zebrocy is a malware used by APT28 (also known as Sofacy), which was reported by
; publisher=Quointelligence; date=2020-09-22; assertion_id=CM:e08daeb493b2dd368eaf56261dc50d1a320c1a54::chunk-00002::ENTITY_RELATION::R4
- malware=Chopstick RAT; predicate=uses; evidence=the “missing piece”: the Chopstick RAT that the original IR team was not capable of identify. 
We know, from experience, that APT28 uses Chopstick RAT for most interesting targets.
; publisher=RSA; date=2015-11-04; assertion_id=CM:4911b137926b6b17044141527980cdb9e4a9cb13::chunk-00011::ENTITY_RELATION::R1
- malware=REGEORG; predicate=used REGEORG version matching NSA report; evidence=VPNs, UNC3524 primarily used compromised internet facing devices. One interesting aspect of UNC3524’s use of REGEORG was that it matched
identically with the version publicly reported by the NSA as used by APT28. At the time of writing, Mandiant cannot conclusively link UNC3524 to
; publisher=Mandiant; date=2022-05-02; a
- malware=multiple variants of malware and exploitation techniques; predicate=is attributed to; evidence=the weaponized documents and the multiple variants of malware and exploitation techniques employed. Finally, 
we detail the infrastructure used and discuss the attribution comparisons with known actor groups such as APT28 
; publisher=MalwareBytes; date=2021-02-24; assertion_id=CM:830252fd24ee5a3
- malware=CORESHELL; predicate=is used in attacks by; evidence=and OnionDuke. The platform also contains the CORESHELL and CHOPSTICK modules made 
popular in the Russian state-sponsored APT28 attacks. CORESHELL is a second stage backdoor 
; publisher=ICIT; date=02/08/2016; assertion_id=AN:6cc38d03649b53205ea47fad7672a39480be93ab::chunk-00090::ENTITY_RELATION::R3

## Q14 (negation) — Quali relazioni sono negate esplicitamente nei report?
rows: 15, 67 ms

- subject=Deep Panda; predicate=responsible_for; object=United States Office of Personnel Management; reports=1
  - evidence [ICIT 02/08/2016]: that Deep Panda was concurrently engaged in cyber-attacks against the United States Office 
of Personnel Management, the Anthem healthcare network, United Airlines, and other 
entities. In December 2015, the Chinese government announced that it had a
- subject=Description section of its header; predicate=signed_with; object=TINYP binary; reports=1
  - evidence [RSA 11/30/2017]: 3.	The TINYP binary has no value in the Description section of its header.
4.	The TINYP binary is not signed.

- subject=Emissary Panda; predicate=share as; object=UPS/APT3; reports=1
  - evidence [ShadowServer 2015-08-10]: However, it is informative to gather definitive evidence that Chinese actors such as 
Wekby/APT18 and UPS/APT3 do not share the same exploit supply chain. This finding 

- subject=Emissary Panda; predicate=share by; object=HYPERBRO; reports=1
  - evidence [Trend Micro 2022-08-12]: rshellmalware family to Iron Tiger.
Despite the fact that same state-sponsored threat actors tend to share their malware
tools (such as gh0st, PlugX, and Shadowpad), this is not the case for HyperBro as far as

- subject=Emissary Panda; predicate=uses; object=PlugX; reports=1
  - evidence [Medium 2021-01-04]: typically considered to be unique to APT27, rather than a commonly shared tool 
such as PlugX. This could indicate that APT27 is responsible for the campaign, or 

- subject=FANCY BEAR; predicate=share as; object=HT_Exploit generator; reports=1
  - evidence [ShadowServer 2015-08-10]: It is not a surprise that Sofacy, a cyber espionage operator believed to be based in Russia, does 
not share the same exploit supply chain as the actors using the HT_Exploit generator ­ many of 

- subject=FANCY BEAR; predicate=exfiltrates; object=Russian cyber-criminal groups; reports=1
  - evidence [ICIT 02/08/2016]: Unlike Russian cyber-criminal groups, APT 28 does not exfiltrate financial information 
from targets and it does not sell the information that it gathers for profit. Instead, APT 28 

- subject=C++; predicate=written_in; object=boothelp.exe; reports=1
  - evidence [Arbor 2018-03-08]: language to another.  We see this with boothelp.exe, which is written in .NET–
instead of C++ like the other components. boothelp.exe is a downloader

- subject=Russia; predicate=opt to of; object=NATO; reports=1
  - evidence [NATO 08/03/2015]: Russia opted to pick a course 
of action not to defeat NATO, 
but NATO’s strategy. 

- subject=the group; predicate=uses; object=Empire PowerShell framework; reports=1
  - evidence [NCCGroup 2020-06-23]: movement activity, using a custom loader, Note that in 2020 the group has completely
switched to using CobaltStrike and is no longer using the Empire PowerShell framework


## Q15 (non_merge) — Quali nomi simili ad APT28/APT29 sono stati tenuti separati, e da quale regola?
rows: 20, 3 ms

- name=apt-28; kept_distinct_from=advanced persistent threat 29 (apt 29; rule=guard
- name=apt-28; kept_distinct_from=advanced persistent threat’ (apt) actor; rule=guard
- name=apt-28; kept_distinct_from=apt 29; rule=guard
- name=apt-28; kept_distinct_from=apt 29, cozy bear, the dukes; rule=guard
- name=apt-28; kept_distinct_from=apt-32; rule=guard
- name=apt-28; kept_distinct_from=apt2; rule=guard
- name=apt-28; kept_distinct_from=apt27 group; rule=guard
- name=apt-28; kept_distinct_from=apt28/2; rule=guard
- name=apt-28; kept_distinct_from=apt29 (aka the dukes, cozy bear and cozy duke; rule=guard
- name=apt-28; kept_distinct_from=apt29 (cozy bear; rule=guard

## Q16 (multi_hop_cross_report) — Quali malware sono usati da più attori diversi, secondo report diversi?
rows: 10, 18 ms

- malware=PlugX; actors=['Winnti', 'Velvet Ant', 'Emissary Panda', 'unknown 5', 'unknown 9', 'whg', 'APT 10', 'Mustang Panda']; reports=21
  - evidence [Positive 2021-01-14]: Winnti uses PlugX in its attacks

- malware=Cobalt Strike; actors=['INC ransomware actors', 'Winnti', 'Molerats组织', 'the group', 'FIN7', 'Earth Lusca', 'SVR actors', 'attackers']; reports=17
  - evidence [www.acronis.com 2026-06-17]: We have observed a mix of red team and commercially available remote access tools. Across different incidents, Cobalt Strike, AnyDesk, ScreenConnect, and TeamViewer were used by INC ransomware actors. These tools are known to be used by many ransomwa
- malware=Mimikatz; actors=['SVR', 'ETSO Attack Group', 'IRON LIBERTY', 'BRONZE BUTLER', 'Asian APT groups', 'Lazarus Group', 'Earth Lusca', 'TaskMasters']; reports=17
  - evidence [CISA 12/13/2023]: executables that are likely to be detected (i.e. Mimikatz) were executed in memory [T1003.001]. 
In several cases SVR attempted to hide their backdoors via: 

- malware=malware; actors=['threat actor', 'OilRig', 'adversaries', 'attackers', 'group of hackers', 'Russians', 'security researchers', 'Libyan Scorpions hacking group']; reports=10
  - evidence [www.genians.co.kr 2026-06-16]: This path is disguised to appear as a legitimate Internet Explorer configuration file. Through this structure, the threat actor likely designed the malware to retain previous operational settings and C2 infrastructure information even after a system 
- malware=Poison Ivy; actors=['APT10', 'APT20', 'Gaza Cybergang', 'Mustang Panda', 'TA428 threat actors', 'DragonOK', 'TAG-26', 'Threat Activity Group 26 (TAG-26)']; reports=9
  - evidence [Cybereason 06/25/2019]: was through the deployment of the PoisonIvy RAT (PIVY). This infamous RAT has been
associated with many different Chinese threat actors, including APT10, APT1, and

- malware=Gh0st RAT; actors=['attacker(s)', 'Chinese-speaking actors', 'Iron Tiger APT', 'Chinese APT groups', 'East-Asian attackers', 'Hidden Lynx', 'Winnti', 'Higaisa']; reports=8
  - evidence [Information Warfare Monitor 03/29/2009]: During the course of the investigation, we infected a honey pot computer with the attacker(s)’ 
malware. We instructed our infected computer to download the attacker(s)’ version of gh0st RAT 

- malware=web shells; actors=['Scarred Manticore', 'UTA0178', 'attacker', 'MuddyWater APT', 'FIN13', 'UNC2596', 'Agrius', 'attackers']; reports=7
  - evidence [Checkpoint 10/31/2023]: Web shells
Scarred Manticore deploys multiple web shells, including those

- malware=Emotet; actors=['Mummy Spider', 'Lazarus', 'TA542 (Mummy Spider)', 'TA505', 'Russian-speaking actors', 'DEV-0193 cluster (Trickbot)', 'TA545', 'Evil Corp']; reports=6
  - evidence [ThaiCERT 06/19/2019]: Mummy Spider advertised Emotet on underground forums until 2015, at which time 

- malware=ShadowPad; actors=['TAG-26', 'Tonto Team', 'CTU researchers', 'PLA-affiliated threat groups', 'Winnti', 'Chinese nationals', 'MSS-affiliated threat groups', 'BRONZE BUTLER']; reports=3
  - evidence [recordedfuture 04/06/2022]: operational technology (OT) vendor using ShadowPad, which 
aligns with activity described in recent Dragos reporting. We 
attribute this particular activity to a separate activity group we 
track as Threat Activity Group 26 (TAG-26). We have observed
- malware=RoyalRoad; actors=['TA413', 'Higaisa', 'Tonto Team', 'Chinese threat actors', 'BRONZE BUTLER', 'TA428', 'Naikon', 'Rancor']; reports=3
  - evidence [Proofpoint 2021-02-25]: mileage from previously disclosed tools like Scanbox and Royal Road by varying the method of their introduction to the victim
environment. Apart from the custom toolsets observed in Exile Rat, Sepulcher, and other now dated implants, TA413 appears to

## Q17 (multi_hop_cross_report) — Quali indicatori (domini, IP, hash) compaiono in report di editori diversi, e quali attori nominano quei report?
rows: 10, 746 ms

- indicator=Agent.BTZ; kind=IOC_DOMAIN; publishers=['GDATA', 'Crysys', 'GData', 'Gdata', 'US-CERT', 'ICIT', 'CIRCL', 'Washington Post', 'Reuters', 'ThaiCERT', 'GovCERT.ch', 'BAE', 'Wired']; reports=14; actors=['APT campaign', 'TeamSpy', 'DarkHotel', 'Animal Farm', 'Shadow Brokers', 'Darkhotel APT']
- indicator=Mail.ru; kind=IOC_DOMAIN; publishers=['GROUP-IB', 'Citizen Lab', 'Kaspersky', 'Bellingcat', 'Lookout', 'Fireeye', 'Group-IB', 'malwarebytes', 'NATO', 'F-Secure']; reports=10; actors=['TA428', 'Chinese APT', 'Chinese group', 'TA428 group', 'TaskMasters', 'Chinese hacker group']
- indicator=www.google.com; kind=IOC_DOMAIN; publishers=['Citizen Lab', 'Circl', 'FoxIT', 'CIRCL', 'Netresec', 'Command Five Pty Ltd', 'Bluecoat', 'CrySyS, BME', 'cisa', 'Novetta']; reports=10; actors=['ISIS', 'Gaza Cybergang', 'Panda', 'actor', 'Chinese group', 'APT20']
- indicator=127.0.0.1; kind=IOC_IPV4; publishers=['Ahnlab', 'Palo Alto Networks', 'PTSecurity', 'Mandiant', 'Dell', 'Positive Technologies', 'Norman', 'Bluecoat', 'Malware.lu, itrust']; reports=9; actors=['attacker', 'Winnti', 'actor', 'the actor', 'Tonto Team', 'threat actor']
- indicator=8.8.8.8; kind=IOC_IPV4; publishers=['IBM', 'CMU SEI', 'Arbor', 'Sophos', 'BlackBerry', 'Checkpoint', 'microsoft', 'Arbor Networks', 'Command Five Pty Ltd']; reports=9; actors=['FIN6', 'LizardSquad', 'MT4', 'adversary', 'Bookworm', 'threat actor group']
- indicator=google.com; kind=IOC_DOMAIN; publishers=['www.rapid7.com', 'Kaspersky', 'Fortinet', 'BlackBerry', 'Certfa', 'ThreatConnect', 'Clearsky', 'Netresec']; reports=8; actors=['Patchwork', 'Chinese-speaking threat actor', 'HAFNIUM', 'APT actors', 'threat actor', 'Gamaredon Group']
- indicator=NTDS.dit; kind=IOC_DOMAIN; publishers=['socradar.io', 'NCCgroup', 'JPCERT', 'US-CERT', 'Dell', 'PaloAlto']; reports=6; actors=['Fox Kitten', 'Chimera APT Group', 'Chimera', 'this threat actor', 'a threat group', 'the adversary']
- indicator=REG.RU; kind=IOC_DOMAIN; publishers=['www.trendmicro.com', 'Group-IB', 'Recorded Future', 'Palo Alto', 'ThreatConnect', 'microsoft']; reports=6; actors=['Gamaredon', 'UAC-0010', 'Shuckworm', 'BlueAlpha', 'Primitive Bear', 'ACTINIUM']
- indicator=bit.ly; kind=IOC_DOMAIN; publishers=['Morphisec', 'Palo Alto Networks, Clearsky', 'BlueCoat', 'MalwareBytes', 'ThaiCERT', 'Citizen Lab']; reports=6; actors=['Red October', 'APT28', 'MuddyWater', 'toolsets', 'LazyScripter', 'APT groups']
- indicator=microsoft.com; kind=IOC_DOMAIN; publishers=['Zscaler', 'Cylance', 'Google', 'Clearsky, Trend Micro', 'CIRCL']; reports=5; actors=['Operation Cleaver', 'Iranian Cyber Army', 'Charming Kitten', 'Iranian actors', 'Salman Ghazikhani', 'Bahman Mohebbi']

## Q18 (multi_hop_cross_report) — Catene attore → malware → vulnerabilità i cui due passi provengono da report diversi
rows: 15, 20 ms

- actor=BlackCat; p1=uses; malware=Cobalt Strike; p2=exploits_2; cve=CVE-2017-0199; reports_hop1=['CM:3efdf94296306b558b39d4b2bfab93cb944a0013']; reports_hop2=['CM:d0b189531bfd952480d2453dc52fae166f5e2d38']
  - evidence [Intrinsec 2023-01-09]: In the recent past, Emotet was known to install the TrickBot malware or more recently Cobalt Strike. The Emotet malware was also known to be
used by Conti operators as well as BlackCat and Quantum operators after Conti operations “ended” in June 2022
- actor=Conti operators; p1=uses; malware=Cobalt Strike; p2=exploits_2; cve=CVE-2017-0199; reports_hop1=['CM:3efdf94296306b558b39d4b2bfab93cb944a0013']; reports_hop2=['CM:d0b189531bfd952480d2453dc52fae166f5e2d38']
  - evidence [Intrinsec 2023-01-09]: In the recent past, Emotet was known to install the TrickBot malware or more recently Cobalt Strike. The Emotet malware was also known to be
used by Conti operators as well as BlackCat and Quantum operators after Conti operations “ended” in June 2022
- actor=CopyKittens; p1=uses; malware=Cobalt Strike; p2=exploits_2; cve=CVE-2017-0199; reports_hop1=['CM:05208f1ec08dcce22f2e0a99eaa27310a108d869']; reports_hop2=['CM:d0b189531bfd952480d2453dc52fae166f5e2d38']
  - evidence [Clearsky, Trend Micro 2017-07-27]: CopyKittens use the free 21-day trial version of Cobalt Strike. Thus, malicious communication generated by 

- actor=Earth Lusca; p1=distributes; malware=Cobalt Strike; p2=exploits_2; cve=CVE-2017-0199; reports_hop1=['CM:870bca331eac48550c2b19d5e931cf673abe8d9b']; reports_hop2=['CM:d0b189531bfd952480d2453dc52fae166f5e2d38']
  - evidence [Trend Micro 2022-01-17]: We have seen ShadowPad samples dropped by Cobalt Strike infections distributed by Earth Lusca to its 

- actor=Earth Lusca; p1=deploys; malware=Cobalt Strike; p2=exploits_2; cve=CVE-2017-0199; reports_hop1=['CM:870bca331eac48550c2b19d5e931cf673abe8d9b']; reports_hop2=['CM:d0b189531bfd952480d2453dc52fae166f5e2d38']
  - evidence [Trend Micro 2022-01-17]: Once Earth Lusca successfully exploits and controls the server, the group will start to install Cobalt Strike 
and perform post-exploitation routines to expand their attack surface. 

- actor=Earth Lusca; p1=performs; malware=Cobalt Strike; p2=exploits_2; cve=CVE-2017-0199; reports_hop1=['CM:870bca331eac48550c2b19d5e931cf673abe8d9b']; reports_hop2=['CM:d0b189531bfd952480d2453dc52fae166f5e2d38']
  - evidence [Trend Micro 2022-01-17]: Once Earth Lusca successfully exploits and controls the server, the group will start to install Cobalt Strike 
and perform post-exploitation routines to expand their attack surface. 

- actor=FIN7; p1=uses; malware=Cobalt Strike; p2=exploits_2; cve=CVE-2017-0199; reports_hop1=['CM:d26eee9aaf68c944c7b606a24e527a22d8f044e9']; reports_hop2=['CM:d0b189531bfd952480d2453dc52fae166f5e2d38']
  - evidence [CertFR 2020-08-20]: • use FlawedAmmyy, Cobalt Strike and TinyMet (BabyMetal for FIN7);

- actor=FSB-affiliated threat actors; p1=affiliate; malware=Turla; p2=exploits; cve=CVE-2025-8088; reports_hop1=['CM:3d4b6ef9ea3d3d64c174b6eaf85434ffa4af8d61']; reports_hop2=['PZ:d3260f33-7a4f-4c23-bc1e-944a6da321ad']
  - evidence [Recorded Future 2019-12-12]: scenario, given that other FSB-affiliated threat actors such as 
Turla have demonstrated an effective ability to use false flags. 

- actor=Gentlemen; p1=affiliate of; malware=LockBit; p2=used_for; cve=CVE-2019-11510; reports_hop1=['PZ:173f8365-909f-4d2c-9601-9c9c2f689626']; reports_hop2=['CM:30d80fc2ff785b0dffdd99d24cec6b35e6555674']
  - evidence [www.welivesecurity.com 2026-06-20]: Gentlemen profile

Gentlemen emerged in late 2025 as a RaaS operation and quickly grew into one of the most active ransomware gangs observed in Q1 2026. The gang offers a generous 90% share to affiliates. Group-IB disclosed that Gentlemen was founded
- actor=Higaisa; p1=attack on; malware=RoyalRoad; p2=exploits; cve=CVE-2018-0798; reports_hop1=['CM:14665d7d4810b9592c7da1d219d6d44f35aac6dd']; reports_hop2=['AN:c02efad2fd7ed95d44749a8f72d57ecb46f9b9af']
  - evidence [Nao-Sec 2021-01-04]: We observed an attack by Higaisa on Royal Road in March 2020.


## Q19 (multi_hop_cross_report) — Per chi sfrutta CVE-2017-11882: quali altri malware usano questi attori, secondo altri report?
rows: 0, 101 ms


## Q20 (multi_hop_cross_report) — Come sono collegati APT28 e APT29 nel grafo (percorso più breve tra relazioni osservate)?
rows: 5, 8 ms

- path=['APT28', 'Ministry of Defense', 'CozyDuke']; predicates=['work for', 'targets']; reports=['AN:bb2713205e66ebc71b31c97af9406ec6387fdb8f', 'AN:bb2713205e66ebc71b31c97af9406ec6387fdb8f']
  - evidence [ThaiCERT 06/19/2019]: and the Ministry of Defense. 
APT28 has demonstrated interest in Eastern European governments and security 

- path=['APT28', 'JAR-16-20296', 'CozyDuke']; predicates=['discuss in', 'discuss in']; reports=['AN:7f8c3d1d34755bd52f850bad0bc2dc1db6783661', 'AN:7f8c3d1d34755bd52f850bad0bc2dc1db6783661']
  - evidence [US-CERT 02/10/2017]: and private sector entities. JAR-16-20296 remains a useful resource for understanding APT28 
and APT29 use of the cyber kill chain and exploit targets. Additionally, JAR-16-20296 discusses 

- path=['APT28', 'FANCY BEAR', 'CozyDuke']; predicates=['alias_of', 'implicate']; reports=['AN:3bda90269f9a49360befe7f9a00f832c57af89c2', 'AN:bb2713205e66ebc71b31c97af9406ec6387fdb8f']
  - evidence [root9b 05/10/2015]: Sofacy, Sednit, Sourface, APT-28, and a host of other 
names are all used to describe this particularly prolific 
and superbly talented group of Russian hackers, which 

- path=['APT28', 'FANCY BEAR', 'CozyDuke']; predicates=['alias_of', 'implicate']; reports=['AN:fb15f1de386ed3102956ff732b50c35ef56548b5', 'AN:bb2713205e66ebc71b31c97af9406ec6387fdb8f']
  - evidence [Palo Alto 09/26/2016]: The Sofacy group, also known as APT28, Pawn Storm, Fancy Bear, and Sednit, continues to add to the variety of

- path=['APT28', 'FANCY BEAR', 'CozyDuke']; predicates=['employs', 'implicate']; reports=['AN:0b30c4bd931d88806fcbd98cb740e5b111fc8f42', 'AN:bb2713205e66ebc71b31c97af9406ec6387fdb8f']
  - evidence [Cylance 02/27/2017]: While investigating some of the smaller name servers that APT28/Sofacy routinely use to host their infrastructure, Cylance discovered another prolonged campaign that appeared to

