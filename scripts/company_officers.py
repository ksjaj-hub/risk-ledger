#!/usr/bin/env python3
"""Reading rules for item 5.02 of an 8-K: does the filing tell, as news, that the company's own chief executive or finance chief leaves,
or that a new one is named? Fixed written patterns, as in company_text.py; no person and no language model reads.

scripts/company_events.py reads each new filing of a large company once (reading) and puts the changes on the page (events): one sentence,
quoted as filed, with its day and link. Nothing says whether a change is good or bad. The test: scripts/company_officers_test.py.

A sentence counts when the office stands in one of three places:
  link    "the Board appointed Jane Doe as the Company's Chief Financial Officer", "resigned from her position as ...": the nearest verb before it decides
  direct  "named Jane Doe Chief Financial Officer"
  holder  "Jane Doe, the Company's Chief Financial Officer, will retire", "our Chief Financial Officer, Jane Doe, resigned": a verb of leaving follows

  python scripts/company_officers.py --selftest     # made-up sentences, no network
"""
import collections, datetime as dt, re, sys

import company_text as ct

ITEM, KINDS = "5.02", ("ceo", "cfo")
ct.TITLES[ITEM] = r"(?:departure|election|appointment|compensatory)\b"      # company_text.py stays as it was tested; it looks up only the title of the item asked for
DEPTH = 60                                          # sentences of the item that are read


# ------------------------------------------------------------------ the words
CEO = r"chief\s+executive(?:\s+officer)?s?\b|(?-i:C\.?E\.?Os?\b\.?)|principal\s+executive\s+officer\b"
CFO = (r"chief\s+financ(?:ial|e)(?:\s+(?:and|&)\s+(?!executive)[\w-]+)?\s+officers?\b|chief\s+(?!executive)\w+\s+(?:and|&)\s+financ(?:ial|e)\s+officers?\b|(?-i:C\.?F\.?Os?\b\.?)"
       r"|principal\s+financial(?:\s+(?:and\s+(?:principal\s+)?accounting))?\s+officer\b")
OFFICE = re.compile(r"(?i)\b(?:(?P<ceo>" + CEO + r")|(?P<cfo>" + CFO + r"))")
WORD = r"(?-i:[A-Z])[\w.&'-]*"                       # a word with a capital letter
PROPER = r"((?:" + WORD + r")(?:\s+(?:&\s+|and\s+(?=" + WORD + r"))?" + WORD + r")*)"
TITLE = (r"(?:the|an?|our|its|his|her|their|new|next|first|permanent|interim|acting|co|sole|full-time|global|group|corporate|executive|senior|vice|presidents?|chair|chairman|chairwoman|chairperson|directors?|members?|of|board|and|"
         r"principal|operating|accounting|financial|finance|chief|officers?|administrative|strategy|treasurer|secretary|partner|managing|founder|company|corporation|firm|registrant|bank|holding|parent|combined|post-closing|post-merger|successor|head|both|respectively|company-wide)")
BETWEEN = r"[\s,/&\u2013\u2014-]+"
BRACKET = r"\([^()]{0,70}\)"
TITLES = r"(?:(?:" + TITLE + r"\b(?:'s?)?|as\s+well\s+as|" + BRACKET + r")" + BETWEEN + r"){0,16}"                 # title words only
FROM_DAY = r"effective\s+(?:as\s+of\s+|on\s+)?(?-i:[A-Z])\w+\s+\d{1,2},\s+\d{4},?\s+and"
LIST = r"(?:(?:" + FROM_DAY + r"|" + TITLE + r"\b(?:'s?)?|" + WORD + r"|as\s+well\s+as|" + BRACKET + r")" + BETWEEN + r"){0,18}"      # titles, and names such as "Nucor's"
NAME = (r"(?:(?:Mr|Ms|Mrs|Dr|Sir)\.?\s+)?(?-i:[A-Z])[\w.'-]*(?:\s+(?:(?:de|van|von|der|la|del|Mc|and)\s+)?(?:(?-i:[A-Z])[\w.'-]*|[\"(][\w.\s]{1,20}[\")])){0,5}"
        r"(?:,?\s+(?:Jr|Sr|II|III|IV|Ph\.?D|M\.?D|CPA)\b\.?)*")
AGE = r"(?:,?\s*(?:age[d]?\s+)?\d\d)?"

# the three places, each up to the office
LINK = re.compile(r"(?i)\b(?P<link>(?:roles?|positions?|offices?|titles?|duties|responsibilit(?:y|ies)|posts?|jobs?|functions?)\s+(?:and\s+\w+\s+)?(?:of|as)|capacity\s+of|as|to\s+be|to|into|be|becom(?:e|es|ing)|became)\s+" + LIST + "$")
DIRECT = re.compile(r"(?i)\b(?:appoint(?:ed|s|ing|ment\s+of)?|nam(?:ed?|es|ing)|elect(?:ed|s|ing)?|hir(?:ed?|es|ing)|select(?:ed|s|ing)?|designat(?:ed?|es|ing)|promot(?:ed?|es|ing)|elevat(?:ed?|es|ing)|assum(?:ed?|es|ing))\s+"
                    r"(?:(?:him|her|them)\s+(?:(?:as|to\s+be)\s+)?)?(?:" + NAME + r"(?:\s+|,\s*(?:age[d]?\s+)?\d\d\s*,\s*))?" + TITLES + "$")
HOLDER = re.compile(r"(?i)(?:(?P<name>" + NAME + r")(?:\s*" + BRACKET + r")?" + AGE + r"(?:\s*,\s*|\s+and\s+(?=currently\b|who\b))(?:who\s+(?:is|serves|has\s+served|currently\s+serves|served|has\s+been)\s+(?:currently\s+)?(?:as\s+)?|currently\s+|(?:the\s+)?current\s+)?)" + LIST + "$")
FRONT = re.compile(r"(?i)(?:^|\b(?:that|and|while|when|of|from|with|by)\s+|[,:;\u2022\u00b7\u25cf]\s*|\)\s*)(?:the\s+company's|the\s+\w+'s|our|its|" + WORD + r"'s?|the|current)\s+" + TITLES + r"$|\bthat\s+" + TITLES + "$")       # its name follows the office

# the verbs
NEW = (r"offer\s+letter\s+with|(?:begin|begins|began|commenc\w+|start\w*|agreed|expected|appointed|elected|selected|named|chosen|asked|hired|designated)\s+(?:to\s+(?:serve|act)|serving|(?:(?:his|her|their)\s+)?service)|appoint(?:ed|s|ing|ment|ments)?|nam(?:ed?|es|ing)|elect(?:ed|s|ing|ion)?|elevat(?:ed?|es|ing|ion)|promot(?:ed?|es|ing|ion)|select(?:ed|s|ing|ion)|"
       r"designat(?:ed?|es|ing|ion)|hir(?:ed?|es|ing)|succeed(?:ed|s|ing)?|succession|assum(?:ed?|es|ing|ption)|becom(?:e|es|ing)|became|join(?:ed|s|ing)?|return(?:ed|s|ing)?|resum(?:ed?|es|ing)|reinstat\w+|replac(?:ed?|es|ing|ement)|tak(?:e|es|en|ing)\s+(?:over|on)|took\s+(?:over|on)|"
       r"step(?:s|ped|ping)?\s+(?:in|into|up)|transition(?:s|ed|ing)?(?!\s+(?:from|out|away))|mov(?:ed?|es|ing)(?!\s+from)|(?:will|to|shall|would)\s+(?:(?:also|then|initially|thereafter|immediately|temporarily|jointly|each|now)\s+)*(?:serve|act)(?!\s+on\b)")
CHIEFS = r"(?:senior|executive|vice|chief|chair\w*|president"
GO = (r"successor\s+to|(?:ceas\w+|no\s+longer|stop\w*)\s+(?:to\s+)?(?:also\s+)?(?:serv\w+|act\w*|be|being|hold\w*|perform\w*)|not\s+(?:to\s+)?(?:also\s+)?(?:serv(?:e|ing)|act|hold)\b|resign(?:ed|s|ing|ation)?|"
      r"retir(?:e|es|ed|ement(?!\s+(?:eligib\w*|plans?|benefits?|age|savings|income|polic\w+|programs?|treatment|vesting|accounts?)\b)|ing(?!\s+" + CHIEFS + r"|directors?|officers?)\b))|step(?:s|ped|ping)?\s+(?:down|aside|back|away|out)|"
      r"depart(?:s|ed|ure|ing(?!\s+" + CHIEFS + r")\b))?|ceas(?:e|es|ed|ing)|leav(?:e|es|ing)(?!\s+of\s+absence)|left|relinquish\w*|terminat(?:ed|es|ion|ing)|mutually\s+terminate|(?:has\s+)?ended(?=\s*,?\s+(?:on|effective|as\s+of)\b)|remov(?:ed|al|ing)|"
      r"separat(?:ed?|es|ion|ing)(?!\s+the\s+(?:roles?|positions?|offices?|functions?|duties)\b)|conclud(?:ed?|es|ing)\s+(?:his|her)\b|no\s+longer|dismiss(?:ed|al)|pass(?:ed|ing)\s+away|passing|death|died|vacat(?:ed?|es|ing)|"
      r"(?:end|complet)(?:ed|s|ing|e|es)?\s+(?:his|her)|not\s+(?:to\s+)?(?:renew|continue|extend)|transition(?:s|ed|ing)?\s+(?:from|out|away)|mov(?:ed?|es|ing)\s+from")
GO = r"(?:" + GO + r")(?!\s+(?-i:Date|Agreement|Time|Period|Letter|Payments?|Benefits?|Plan|Term|and\s+(?:General\s+)?Release|and\s+(?:Consulting|Transition|Release|Separation|Severance)))"       # "Separation Date" is no verb
SAME = (r"serv(?:e|ed|es|ing|ice)|held|holds?|was|were|is|are|been|being|worked|working|led|leads|leading|acts?|acted|acting(?!\s+(?:chief|president|principal|ceo|cfo|chair))|continu(?:e|es|ed|ing)|remain(?:s|ed|ing)?|"
        r"employ(?:ed|s|(?<!his\semploy)(?<!her\semploy)(?<!their\semploy)ment)|report(?:s|ed|ing)?\s+(?:directly\s+)?to|experience\w*|tenure|capacity|background|career|attributes|"
        r"retain(?:ed|s|ing)?|retention|grant(?:ed|s)?|award(?:ed|s)?|receiv\w+|paid|increas\w+|approv\w+\s+(?:an?|the|new|certain)")
VERB = re.compile(r"(?i)\b(?:(?P<go>" + GO + r")|(?P<new>" + NEW + r")|(?P<same>" + SAME + r"))\b")
TO_OFFICE = re.compile(r"(?i)\b(?:appoint|promot|elevat|elect|nam|design|assign|add)\w*\s+(?:of\s+)?(?:" + NAME + r"(?:\s*" + BRACKET + r")?(?:\s*,[^;]{0,140},)?)?\s*$|\b(?:appointment|promotion|election)s?\s+of\s+[^;]{0,260}\band\s+" + NAME + r"\s*$"
                       r"|\b(?:return|transition|mov|succe|ascen|advanc|ris)\w*\s+(?:from\s+[^;]{0,120}\s*)?$|\b(?:promotion|appointment|elevation|election)\s*$")      # "promoted Jane Doe to"
LEAVES = re.compile(r"(?i)\b(?:" + GO + r"|entered\s+into\s+an?\s+(?:[\w&]+\s+){0,4}?separation\b|(?:be|been|is|was|being)\s+(?:succeeded|replaced)\s+by|transition(?:s|ed|ing)?\s+(?:to|into)\s+(?:an?|the|his|her|executive|non|senior|strategic|advis\w+|special)\b)\b")
OTHER_POST = re.compile(r"(?i)\s*(?:(?!as\b|from\b|of\b)\w+\s+){0,5}?(?:as|from|of|on)\s+(?:(?:his|her|the|its|our|an?|their)\s+)?(?:(?:current\s+)?(?:role|position|seat|service|duties|office)s?\s+(?:as|on|of|with)\s+)?(?:(?:an?|the|its|our|" + WORD + r"'s?)\s+)*"
                        r"(?:company's\s+)?(?:(?:executive|non-executive|independent|interim|lead|senior|group)\s+)*\"?(?:chair\w*|directors?\b|members?\b|board\b|principal\s+accounting|chief\s+(?!executive|financ)\w+|president\b|vice\s+president|secretary\b|treasurer\b|general\s+counsel|controller)")      # "will retire as Chairman"

# parts of a sentence that tell nothing new, blanked before the places are looked for
MORE = r"(?:,\s+(?:" + TITLES + r")(?:" + CEO + "|" + CFO + r"))*"
STAY = re.compile(r"(?i)\b(?:(?:will|shall|to|and|has\s+agreed\s+to|would|who)\s+)?(?:continue[sd]?|continuing|remain(?:s|ed|ing)?)\s+(?:(?:to\s+(?:also\s+|concurrently\s+)?(?:serve|act)|serving|employed|on|employment)\s+)?(?:in\s+(?:his|her|their|the)\s+(?:\w+\s+)?(?:roles?|positions?|capacity)\s+(?:as|of)|as|with)\b[^.;,]*" + MORE +
                  r"|\bcontinu(?:e|es|ed|ing)\s+to\s+(?:also\s+|concurrently\s+)?(?:be|hold)\s+(?:the|our|its|an?|his|her)\b[^.;,]*" + MORE + r"|\bin\s+addition\s+to\s+(?:his|her|their|serving|its|being|(?:(?:Mr|Ms|Mrs|Dr)\.\s+)?[\w'-]+'s?)\s[^.;,]*" + MORE +
                  r"|\bin\s+(?:his|her|their)\s+(?:\w+\s+)?(?:capacity|roles?|positions?)\s+as\b[^.;,]*" + MORE + r"|\b(?:while|and)\s+(?:also\s+)?(?:continuing|remaining|retaining)\b[^.;,]*" + MORE +
                  r"|\b(?:during|throughout|for)\s+(?:his|her|their|the)\s+(?:\w+\s+)?(?:term|tenure|service|employment|period)\s+(?:of\s+(?:his|her|their)\s+\w+\s+)?as\b[^.;,]*" + MORE + r"|\b(?:medical|temporary|family|paid|parental|personal|maternity|sick)\s+leave\b|\bleave\s+of\s+absence\b"
                  r"|\bretain\w*\s+(?:his|her|the)\s+(?:\w+\s+)?(?:title|role|position)s?\b[^.;,]*" + MORE + r"|\b(?:earlier|prior|sooner)\s+(?:death|resignation|retirement|removal|disqualification|termination)\b[^.;]{0,120}")
CLAUSE = re.compile(r"(?i)\bin\s+(?:connection|conjunction|consideration|light|recognition|respect|anticipation)\s+(?:with|of)\s+(?:(?:his|her|their|the|this|these|such|any)\b|(?:(?:Mr|Ms|Mrs|Dr)\.\s+)?[\w.'-]+(?:\s+[\w.'-]+){0,3}?'s?\b)[^,;]{0,200}?(?:,|;|$)"
                    r"|\b(?:as\s+a\s+result\s+of|following|upon|after|until|pending|prior\s+to|before|during|given)\s+(?:his|her|their|the|such|(?:(?:Mr|Ms|Mrs|Dr)\.\s+)?[\w.'-]+(?:\s+[\w.'-]+){0,2}'s?)\s+(?:\w+\s+){0,2}(?:appointment|promotion|election|retirement|resignation|departure|transition|succession|separation|reinstatement|return)\b[^,;]{0,160}?(?:,|;|$)")
QUOTED = re.compile(r"\((?:\w+\s+){0,3}\"[^()]*\)")
CAREER = re.compile(r"(?i),\s*(?:who\s+(?:is|has|was|had|currently|most|previously|serves|served)|currently|presently|previously|formerly|most\s+recently)\b(?:(?!\b(?:(?:has|have|had)\s+been|was|were|is|will(?:\s+be)?)\s+(?:also\s+|then\s+|subsequently\s+)?(?:appointed|elected|named|promoted|selected|designated|hired|retir\w+|resign\w*|step\w*)\b)[^;])*?,(?=\s+(?:as|to)\b)|(?i:,\s*(?:previously|formerly|most\s+recently)\s+(?:the|our|its|\w+'s)\s+[^;]{5,140}?,)(?=\s+(?:has|have|was|were|will)\b)")

# what makes it no news: a condition, pay, a career told, an office of someone else
IF = re.compile(r"(?i)\b(?:at\s+the\s+(?:end|expiration)\s+of\s+(?:the|his|her)\s+(?:\w+\s+)?term|if|in\s+the\s+event|considered\s+for|\bright\s+to\s+be|binding\s+right|unless|whether|upon\s+(?:an?|any)|should|qualifying|good\s+reason|without\s+\W?cause|entitled|eligible|provided\s+that|upon\s+the\s+(?:commencement|appointment|hiring|election|naming|selection|start)\b[^,;]{0,60}\b(?:permanent|successor|long-term|replacement))\b")
KEEP = re.compile(r"(?i)\breflects?\b[^;]{0,60}$|\b(?:extend|renew|amend|supplement)\w*\b[^;\u2022]{0,170}$|\b(?:compensation(?!\s*(?:committee|and|&|,))|salary|awards?|bonus(?:es)?|grants?|retention|stipend)\b[^;]{0,200}$|\b(?:not\s+(?:be\s+|been\s+|being\s+)?|newly[\s-]+)$"
                  r"|\b(?:until|through|pending|before|prior\s+to|earlier\s+of|later\s+of|subject\s+to|contingent\s+(?:up)?on)\b[^,;]{0,40}$")
PAST = re.compile(r"(?i)\b(?:worked\s+(?:at|for|with)|last\s+year|when\s+(?:he|she)|went\s+on\s+to|previously\s+entered|prior\s+to\s+(?:joining|his|her|that|this|serving|becoming|being)|before\s+(?:joining|that|becoming|being)|previously\s+(?:served|held|was|worked|the)|formerly|"
                  r"since\s+(?:\w+\.?\s+){1,4}(?:became|was|joined|appointed)|(?:he|she)\s+(?:was\s+)?(?:first\s+)?(?:joined|served)|where\s+(?:he|she)|until\s+(?:his|her)|most\s+recently|at\s+which|\(when|who\s+(?:was|has\s+been|had\s+been)\s+(?:subsequently|later|previously|initially)|(?:initially|subsequently)\s+appointed)\b")
YEAR = re.compile(r"(?i)^[^.;]{0,70}?\b(?:in|since|from|until|on|effective|as\s+of|between)\s+(?:\w+\s+)?(?:\d{1,2},\s+)?((?:19|20)\d\d)\b")
NOT_HERS = re.compile(r"(?i)(?:\b(?:advis[eo]rs?|assistant|counsel|reports?|reporting|chief\s+of\s+staff|successor|subordinate|delegated?|notice|available|assistance|support|counselor)\s+(?:directly\s+|exclusively\s+)?to\s+(?:the\s+|our\s+|its\s+)?(?:[\w'.]+,?\s+){0,5}"
                      r"|\b(?:deputy|assistant|associate|division(?:al)?|segment|regional|business\s+unit|an?\s+(?:sitting\s+|public\s+company\s+|former\s+)|former|then-?\s?|public\s+company|office\s+of\s+the|unit|each|(?:recently|newly)[\s-]+(?:appointed|named|hired|elected|promoted))\s*|\breport(?:s|ing)?\s+(?:directly\s+|exclusively\s+)?to\b[^;.]{0,120}"
                      r"|\b(?:requested|approved|determined|directed|assigned|recommended|delegated|made|designated|overseen|held)\s+(?:\w+\s+){0,3}by\s+(?:the\s+|our\s+|its\s+)?(?:[\w'.]+\s+){0,6}|\bformer\s+(?:[\w,&]+\s+){0,8}|\ban?\s+)$")       # "Senior Advisor to the"
NO_OFFICE = re.compile(r"(?i)\s+(?:(?-i:Emeritus|Transition|Succession|Offer|Employment|Agreement|Award|Compensation|Effective|Separation|Letter|Start|Commencement|Period|Search|Term|Retirement)\b|(?:(?-i:[A-Z])[\w-]+\s+){1,3}(?-i:Awards?|Grants?|Plan|Agreement|Program)\b|(?:advis[eo]rs?|transition|succession|search|compensation|selection|offer\s+letter|employment\s+agreement|awards?)\b|roles?\s+(?:at|with|in)\b)")
SKIP = re.compile(r"(?i)^\W*(?:if|where|should|in\s+the\s+event|there\s+(?:are|is|were)\s+no|other\s+than|except|with\s+the\s+exception\s+of)\b|,\s+who\s+will\b[^;]*?,\s+will\s+(?:also\s+)?(?:be\s+(?:an?\s+)?(?:participants?|eligible|entitled|paid)|receive|participate)\b"
                  r"|\bdefinition\s+of\b[^;]{0,60}\bto\s+mean\b|^\W*(?:pursuant\s+to|under)\s+(?:the\s+terms\s+of\s+)?(?:the|his|her|their|its|our|this|these|those|each|an?|such|(?:(?:Mr|Ms|Mrs|Dr)\.\s+)?[\w-]+'s?)\s+(?:(?!merger|transaction|combination|purchase|cooperation|investment|contribution)[\w'&.]+\s+){0,5}?(?:agreements?|letters?)\b|^\W*this\s+follow(?:s|ed)\b")
SEVERANCE = re.compile(r"(?i)\b(?:severance|qualifying\s+termination|change\s+in\s+control|outplacement)\b")

# what the sentence itself calls old
TOLD = r"(?:disclosed|announced|reported)"
RETOLD = re.compile(r"(?i)\bconsistent\s+with\s+(?:(?:its|the|our)\s+)?previous(?:ly)?\s+(?:disclos|announc)\w+|\bas\s+(?:was\s+)?previously\s+" + TOLD + r"\b|\b(?:form\s+)?8-k\s+(?:also\s+)?(?:disclosed|reported|announced|describ\w+)|\bwe\s+(?:also\s+)?(?:previously\s+)?(?:reported|disclosed)\s+that\b"
                    r"|\bfollowing\s+the\s+previous\s+announcement\b|\bannouncements?\s+(?:previously|earlier)\s+made\b|\bpreviously\s+made\s+announcement|\bfiled\s+(?:with\s+[\w\s.,&\"()]{0,80}?)?(?:an?|its|the)\s+(?:current\s+report|form\s+8-k|original)|\bcurrent\s+report\s+on\s+form\s+8-k\s+(?:filed|dated)|\b(?:original|initial|prior)\s+(?:form\s+)?(?:8-k|report|filing)\b"
                    r"|(?:^\W*(?:also,?\s+)?|\()as\s+(?:\w+\s+){0,2}?(?:previously\s+)?(?:reported|disclosed|announced|described)\b|^\W*(?:was|were)?\s*previously\s+" + TOLD + r"\b|^[^;]{0,120}?\bpreviously\s+" + TOLD + r"\s+(?:that|on|in)\b"
                    r"|\bpreviously[\s-]+" + TOLD + r"\s+[^,;]{0,60}?\b(?:appointment|promotion|election|retirement|resignation|departure|transition|succession|separation|plans?)\b")
RETOLD_AFTER = re.compile(r"(?i)^[^.;,()]{0,60}\(as\s+(?:previously|recently)\s+" + TOLD + r"\b|^[^.;,]{0,60},?\s+as\s+(?:\w+\s+)?(?:detailed|described|disclosed|reported|announced)\s+(?:in|on)\s+(?:the\s+company's|our|its|the)\s+(?:current\s+reports?|form\s+8-k)\b|\beach\s+(?:of\s+which\s+(?:was|were)\s+)?(?:as\s+)?previously\s+" + TOLD + r"\b")
ALL_TOLD = re.compile(r"(?i)\b(?:(?-i:CEO|CFO)|chief\s+(?:executive|financial)\s+officer|leadership|executive|management)\s+(?:transition|succession|change)s?\s+(?:plan\s+)?(?:(?:that|which)\s+(?:was|were)\s+)?(?:initially|previously|originally|first)\s+" + TOLD + r"\b")
MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DAY = re.compile(r"\b(" + MONTHS + r")\s+(\d{1,2}),\s+(\d{4})\b")
LASTING = re.compile(r"(?i)\b(?:upon|until|when|once|after|following|on\s+the\s+date)\b[^,;]{0,60}\b(?:permanent|successor|replacement)\b")
WEEKS = 20                                           # days: a change is due at the SEC within four business days, so one with an older date was told before
FOR_NOW = re.compile(r"(?i)\b(?:interim|acting|temporar\w+)\b")


# ------------------------------------------------------------------ which company, and who
LEGAL = set("inc incorporated corp corporation co company companies plc ltd limited llc lp nv sa ag se the and of".split())
OURS = re.compile(r"(?i)(?:the\s+)?(?:company|corporation|registrant|firm|bank|trust|board|parent|holding\s+compan\w+|issuer|partnership|group|combined\s+company|surviving\s+\w+|fund|operating\s+partnership|general\s+partner|managing\s+general\s+partner)\b")
UNITS = re.compile(r"(?i)\b(?:north|south|latin|central|americas?|international|europe\w*|asia\w*|emea|apac|u\.?s\.?a?\.?|united\s+states|china|india|japan|retail|consumer|commercial|worldwide|division|segment|unit|wholesale|enterprise|services|products|solutions|health\w*|aerospace|bank(?:ing)?|insurance|"
                   r"securities|capital|markets|wealth|asset|foods?|beverages?|devices?|cloud|digital|media|studios?|entertainment|sports|stores|brands?|energy|power|gas|renewables|operations|industrial|technolog\w+|software|systems|consult\w*|advisory|research|institutional|mortgage|lending|"
                   r"pharma\w*|medical|surgical|vision|dental|automotive|networks?|mobility|corporate\s+&\s+investment|private|regional|community|recruit\w*|outsourc\w+|staffing|logistics|leasing|manufacturing|distribution)\b")
KIN = re.compile(r"(?i)\b(?:inc|corp|corporation|llc|ltd|plc|company|co|l\.?p|holdings|group|bancorp|partners)\b")


def names_then(name, former, filed):
    """The names that the company bore when it filed: within the year before, and up to two weeks later. former: [name, the last day it was used].
    "Square" has been a unit of Block since 2021, and "People" was one of IAC before IAC took that name."""
    day = dt.date.fromisoformat(filed)
    start, end = str(day - dt.timedelta(365)), str(day + dt.timedelta(15))
    return [name] * all(last < end for _, last in former) + [n for n, last in former if last >= start]


class Company:
    """The words that mean the company itself: its names at the time, tickers, initials, and the short names the filing gives it."""

    def __init__(self, names, tickers, sen):
        words = lambda t: re.findall(r"[a-z0-9]+", t.lower())
        self.words, self.short, self.others, given = {*(t.lower() for t in tickers), *(z for n in names for z in words(n))}, set(), set(), []
        self.whole = ["".join(words(n)) for n in names]
        self.initials = {sign.join(z[0] for z in w) for n in names for w, sign in ((words(n), ""), ([z for z in words(n) if z not in LEGAL], ""), ([z for z in words(n) if z not in LEGAL], "&"))}
        for x in sen[:12]:
            for m in re.finditer(r"\(([^()]{2,160})\)", x):              # Acme Corporation ("Acme" or the "Company")
                q = {re.sub(r"^the\s+", "", z.strip(" ,.").lower()) for z in re.findall('"([^"]+)[",]', m.group(1))}
                before = x[:m.start()].rstrip(" ,")
                n = re.search(r"(?:" + WORD + r"(?:,?\s+(?:&\s+|of\s+|and\s+)?" + WORD + r")*)$", before)
                n = n.group(0) if n else ""
                last = re.split(r",\s+(?!(?:Inc|Corp|Co|Ltd|LLC|Limited|L\.?P|N\.A|S\.A|LP)\b)|\s+of\s+", n)[-1]
                if not self.means(n) and {*words(last)} - LEGAL and self.means(last):
                    n = last                         # "Chief Financial Officer of Acme Corporation"
                if not q and re.fullmatch(r"[A-Z][\w&.]*(?:\s+[A-Z][\w&.]*){0,3}", m.group(1)) and KIN.search(n):
                    q = {m.group(1).lower()}         # Acme Holding Company (Acme Holdings)
                if q and n and not re.search(r"(?i)\b(?:subsidiar(?:y|ies)|affiliates?|division|unit|parent(?:\s+company)?)\s+of\s+(?:the\s+)?$", before[:len(before) - len(n)]):
                    given.append((n, q))
                if {"company", "corporation", "registrant", "firm", "we", "parent"} & q:
                    self.short |= q
        bare = [{*words(re.sub(r"/\w+/?\s*$", "", n))} - LEGAL for n in names]
        full = [f for f, _ in given if any(b and b <= {*words(f)} for b in bare)]
        for f, q in given:
            if self.means(f):                        # with "NCR Atleos Corporation" in the same filing, "NCR Corporation" is another company
                if full and f not in full and KIN.search(f) and not q & self.short:
                    self.others |= {*q, f.lower()}
                else:
                    self.short |= q

    def means(self, t):
        x = re.sub(r"'s?$", "", t.strip(" ,.").lower())
        if x in self.others:
            return False
        w = re.findall(r"[a-z0-9]+", x)
        rest = lambda a: all(z in self.words or z in LEGAL for z in re.findall(r"[a-z0-9]+", x[len(a):]))
        return (all(z in self.words for z in w if z not in LEGAL) or x in self.short or any(x.startswith(a + " ") and rest(a) for a in self.short if len(a) > 1)
                or len(x) > 3 and any(re.sub(r"\W", "", x) in n for n in self.whole) or 1 < len(x) < 6 and any(i.startswith(x.replace(".", "")) for i in self.initials))


def own(after, us):
    """Do the words after the office leave it this company's? Not "of Marsh Risk", "- International", "of its retail business", "of Acme Corp"."""
    a = re.sub(r"^((?:of|for|at)\s+(?:the\s+)?)\"", r"\1", re.sub(r"^\s*(?:\([^)]*\)\s*)?", "", after))
    is_us = lambda t: bool(OURS.match(t)) or us.means(t)
    d = re.match(r"\s*(?:of|for|at)\s+(?:(?:each|both)\s+(?:of\s+)?)?(?:the\s+)?" + PROPER + r"\s+and\s+(?:its|the|our)\b", a)
    if d and is_us(d.group(1)):
        return True                                  # "of each of Park and its bank"
    if re.match(r"(?i),?\s*(?:of|for|at)\s+(?:the\s+|its\s+|our\s+|an?\s+)?[^,.;]{0,70}?\b(?:business(?:es)?|division|segment|unit|subsidiar\w+|region|brands?|affiliates?)\b", a) and not re.match(r"(?i),?\s*of\s+(?:the\s+)?(?:company|corporation)\b(?!'s)", a):
        return False
    if re.match(r"(?i),?\s*(?:of|for|at)\s+(?:(?:the\s+)?(?:company|corporation|firm|bank)'s|our|its)\s+(?!(?:\w+\s+){0,2}(?:board|parent|holding\s+company|general\s+partner|manag\w+)\b)\w", a):
        return False                                 # "of the Company's Digital platform"
    d = re.match(r"(?i:\s*(?:and|&)\s+(?P<post>(?:(?:" + TITLE + r"|controlling|majority|shareholder|stockholder|owner|investment|risk|legal)\s+){1,6}?)of\s+(?:the\s+)?)(?P<x>" + PROPER + ")", a)
    if d and not is_us(re.split(r"\s+and\s+", d.group("x"))[0]) and (KIN.search(d.group("x")) or re.match(r"(?i)(?:president|chair\w*)\s+$", d.group("post")) and not UNITS.search(d.group("x"))):
        return False                                 # "Chief Executive Officer and President of Acme Gas Company"
    if re.match(r"(?i)\s*(?:and|&)\s+[^.;,]{0,60}?\bof\s+the\s+(?:new\s+)?(?:spun-?off|separated|standalone|stand-alone)\s+(?:\w+\s+)?(?:company|entity|business)\b", a):
        return False
    if re.match(r"(?i),?\s*(?:(?:of|at)\s+an?|(?:of|for|at|with)\s+(?:the\s+)?(?:another|several|various|two|multiple|publicly|other|independent|separate|standalone|stand-alone|spun-?off))\b", a):
        return False
    d = re.match(PROPER, a)
    if d and UNITS.search(d.group(1)):
        return False                                 # "CEO Asia Pacific"
    if re.match(r"\s*" + WORD + r"\s+\(as\s+(?:defined|described)\b", a):
        return False
    d = re.match(r"(?i:,?\s*(?:and\s+)?(?:as\s+)?(?:an?\s+)?(?:member\s+of\s+(?:the\s+)?board(?:\s+of\s+directors)?|director|board\s+member)\s+(?:of|at)\s+(?:the\s+)?)(?!Directors\b|Board\b)" + PROPER, a)
    if d and not is_us(d.group(1)):
        return False                                 # "... and a director of H&R Block, Inc."
    d = re.match(r"(?:of|at|for)\s+(?:the\s+)?([a-z]+[A-Z]\w*(?:\s+" + WORD + r")*)", a)
    if d and not us.means(d.group(1)):
        return False                                 # "of eDial"
    d = re.match(r"\s*(?:of|at)\s+(?:the\s+|its\s+)?(?:(?!and\b|or\b|the\b)[a-z-]+\s+){1,3}" + PROPER, a)
    if d and not is_us(d.group(1)) and not re.match("(?:" + MONTHS + r")\b", d.group(1)):
        return False
    m = re.match(r"(?:,?\s*(?:of|for|at|with)\s+(?:(?:the|both|each\s+of)\s+)?|\s*(?P<mark>[,\u2013\u2014-])\s*)" + PROPER, a)
    if not m:
        return True
    x, mark = m.group(2), m.group("mark")
    if OURS.match(x) or re.match(r"(?:Mr|Ms|Mrs|Dr)\b", x):
        return True
    if mark is None:
        return us.means(re.split(r"\s+and\s+", x)[0]) or us.means(x)
    if re.match(r"(?:Inc|Effective|Mr|Ms|Dr|Mrs|President|Chief|Chair\w*|Executive|Senior|Treasurer|Secretary|Director|Principal|Vice|Corporate|The|Interim|Member|Head|General(?=\s+(?:Counsel|Manager|Partner))|Each|In|On|As|To|And|Co)\b", x):
        return True
    if mark == "," and re.match(r"\s+of\s", a[m.end():]) and not re.search(r"(?i)\b(?:finance|treasury|strategy|operations|technology|administration|development)\b", x):
        return False                                 # "Chief Executive Officer, Pool of Pentair"
    if mark != ",":
        return us.means(x) or bool(re.match(NAME + r"\s+(?:will|has|is|notified|informed|was)", a.lstrip(" \u2013\u2014-")))
    if KIN.search(x) or us.means(x):
        return us.means(x)
    first = re.sub(r"'s?$", "", x.split()[0].lower())
    return not (first in us.words or first in us.short or UNITS.search(x))


SUFFIX = r"(?:,?\s+(?:Jr|Sr|II|III|IV|Ph\.?D|M\.?D|CPA)\b\.?)+$"
KEPT = r"(?i)\b(?:interim|acting|former|co)\b"       # not the office itself


class Name(str):
    """A surname that remembers the first name, so that a son is not taken for his father."""

    def __new__(cls, t):
        t = re.sub(r"'s?$", "", re.split(r"\s+(?=(?:Executive|Senior|Vice|President|Chief|Interim|Acting|Chair\w*|Co-\w+|Principal|Corporate|Managing|Director|Treasurer|Secretary)\b)", t)[0])      # "named Jane Doe Interim Chief"
        me, w = str.__new__(cls, re.sub(SUFFIX, "", t).split()[-1].strip(".,")), t.split()
        me.first = "" if len(w) < 2 or re.match(r"(?:Mr|Ms|Mrs|Dr|Sir)\b", t) else w[0].strip(".,")[:3]
        return me


def same_person(p, others):
    return bool(p) and any(p == q and (not p.first or not q.first or p.first == q.first) for q in others)


def firsts(sen, surname):
    """The first names that go with this surname in the filing."""
    no = re.compile(r"(?i)(?:" + TITLE + r"|company's|co-\w+|as|on|in|to|when|while|that|if|also|however|further|additionally|effective|upon|with|during|since|both|each|neither|accordingly|inc|corp)\W*$")
    out = set()
    for x in sen:
        for m in re.finditer(r"((?:(?:[A-Z][\w.'-]*|[\"(][\w.\s]{1,20}[\")])\s+){1,5})" + re.escape(surname) + r"\b", x):
            w = [z for z in m.group(1).split() if not no.match(z)]
            if w and not any(z.strip(".") in ("Mr", "Ms", "Mrs", "Dr") for z in m.group(1).split()):
                out.add(w[0][:3])
    return out


NO_PERSON = r"The|Company|President|Chief|Executive|Senior|Vice|Interim|Chair\w*"
SKIPPED = re.compile(r"(?i)(?:\s*,\s*(?:(?:the|an?|our|its|who|currently|current|age|aged|\d\d)\b|(?:" + TITLE + r")\b)[^;]*,?|\s*,\s*\d\d\s*,|\s*,)?\s*(?:(?:has|have|had|will|was|were|is|are|been|being|be|to|would|shall|also|then|immediately|and|temporarily)\s+)*$")


def person(head, verb, us):
    """The surname of the one who is named: after "appointed", else before the verb. "" when it cannot be told."""
    if re.match(r"(?i)appoint|nam|elect|elevat|promot|select|designat|hir|return|reinstat", verb.group(0)):
        rest = head[verb.end():]
        m = re.match(r"\s+(?:of\s+)?(" + NAME + ")", rest) or re.match(r"(?i)\s+(?:of\s+)?" + TITLES + "(?:" + CEO + "|" + CFO + r")(?:\s*" + BRACKET + r")?,?\s+(" + NAME + ")", rest)
        if m and not re.match("(?:" + NO_PERSON + r")\b", m.group(1)) and not us.means(m.group(1)):
            return Name(m.group(1))
    before = blank(re.compile(r"\([^()]*\)"), head[:verb.start()])
    for m in reversed(list(re.finditer(r"(?<![\w.])" + NAME, before))):
        if (not re.match("(?:" + NO_PERSON + r"|On|In|As|Effective|Board|Officer|Director\w*|Inc|Corp\w*|" + MONTHS + r")\b", m.group(0)) and SKIPPED.match(before[m.end():]) and not us.means(m.group(0))
                and not re.search(r"\b(?:Head|President|Director|Manager)\s+of\s+$", before[:m.start()])):
            return Name(m.group(0))
    return ""


# ------------------------------------------------------------------ one sentence
Hit = collections.namedtuple("Hit", "kind who at verb")      # "new" or "go", the surname of the one named, where the office and the verb stand
office = lambda m: "ceo" if m.group("ceo") else "cfo"
blank = lambda pattern, x: pattern.sub(lambda m: " " * len(m.group(0)), x)       # places stay the same

IS_NOW = re.compile(r"(?i)(?P<name>" + NAME + r")(?:\s*" + BRACKET + r")?" + AGE + r"\s*,\s*(?:who\s+(?:is\s+|(?:currently\s+|presently\s+|also\s+)?serves\s+as\s+|has\s+(?:also\s+)?(?:served|been\s+serving)\s+as\s+|has\s+been\s+)"
                    r"|(?:currently|presently)\s+(?:serving\s+as\s+)?|serving\s+as\s+)(?P<title>" + LIST + ")(?=" + CEO + "|" + CFO + ")")
TITLE_FIRST = re.compile(r"(?i)\b(?:appoint|elect|nam|select|designat|promot)\w*\s+(?P<title>" + TITLES + ")(?=" + CEO + "|" + CFO + ")")       # "appointed the Company's Chief Executive Officer, Jane Doe, as"
AFTER_SERVING = re.compile(r"(?i)\b(?:after\s+(?:previously\s+)?(?:having\s+)?serv(?:ing|ed)|from\s+(?:his|her)\s+(?:prior|previous|former)\s+(?:roles?|positions?|titles?))\s+as\b[^.;]*")


def holders(x, us, held):
    """Adds to held, {office: surnames}, who holds an office already by this sentence. Returns the offices that the one named has held before."""
    for m in IS_NOW.finditer(x):
        o = OFFICE.match(x[m.end():])
        if o and own(x[m.end() + o.end():], us) and not re.search(KEPT, m.group("title")):
            held[office(o)].add(Name(m.group("name")))
    for m in TITLE_FIRST.finditer(x):
        o = OFFICE.match(x[m.end():])
        n = o and re.match(r"(?:\s*" + BRACKET + r")?,\s+(" + NAME + r")(?:\s*" + BRACKET + r")?,\s+(?:as|to)\b", x[m.end() + o.end():])
        if n and not re.search(KEPT, m.group("title")):
            held[office(o)].add(Name(n.group(1)))
    for m in OFFICE.finditer(x):
        pre = x[:m.start()]
        w = HOLDER.search(pre)
        if w and not LINK.search(pre) and not DIRECT.search(pre) and not re.search(r"(?i)\b(?:interim|acting|former|co-)\W*(?:\w+\W+){0,4}$", pre[-60:]) and own(x[m.end():], us):
            held[office(m)].add(Name(w.group("name")))
    out = set()
    for m in AFTER_SERVING.finditer(x):
        for o in OFFICE.finditer(m.group(0)):
            if own(m.group(0)[o.end():], us) and not re.search(r"(?i)interim|acting", m.group(0)[:o.start()]):
                out.add(office(o))
    return out


TELLS_WHO = re.compile(r"(?i)\bwho\s+(?:currently\s+|has\s+|most\s+recently\s+)?$")
AS_WELL = re.compile(r"(?i)\b(?:same|such|well|capacity|assistance|services|requested|reasonably|known)\s+$")
STAYS = re.compile(r"(?i)\b(?:remain|continu)\w*\b[^;]{0,160}\b(?:he|she)\s*$")
DUTIES = re.compile(r"(?i)\b(?:responsibilit(?:y|ies)|duties|functions?|tasks?|oversight|reporting)\b[^,;]{0,80}$|^\W*(?:[\w',]+\s+){0,4}?(?:responsibilit(?:y|ies)|duties|functions?|oversight|reporting)\b[^;]{0,160}$")


def by_link(seg, post, at, link, us, held, foreign):
    """"appointed Jane Doe as the Company's Chief Financial Officer": a Hit, or None. False when the words only say who someone is ("Jane
    Doe, who serves as our Chief Financial Officer, will retire"): then the other places count."""
    if any(not OURS.match(z) and not us.means(z) for z in re.findall(r"(" + WORD + r"(?:\s+(?:&\s+)?" + WORD + r")*)'s?\s", link.group(0)[len(link.group("link")):] + " ")):
        return None                                  # "as Acme's Chief Executive Officer"
    if any(re.match(r"\s+(?:of|at|for)\s", link.group(0)[o.end():]) and not own(link.group(0)[o.end():], us) for o in OFFICE.finditer(link.group(0))):
        return False                                 # "becoming Chief Executive Officer of Acme, Jane Doe, our Chief Executive Officer, ..."
    word = link.group("link").lower()
    if word == "as" and AS_WELL.search(seg[:link.start()]):
        return None
    if word in ("to", "into"):                       # "assistance to Jane Doe, the Company's new Chief Executive Officer" is no change
        n = re.match(r"(?i:to|into)\s+(" + NAME + r"),\s", link.group(0))
        if (re.search(r"(?:Mr|Ms|Mrs|Dr)\.|,\s+(?:the|our|its)\b|,\s+who\b|(?i:\b(?:new|next|successor|permanent)\s+$)", link.group(0))
                or n and not re.match(r"(?i)" + TITLE + r"\b", n.group(1).split()[0]) and not us.means(n.group(1))):
            return None
    head = seg[:link.start() + (len(word) if word.startswith("bec") else 0)]
    if word in ("be", "to be") and re.search(r"(?i)\b(?:ceas\w+|no\s+longer)\s+$", head):
        return Hit("go", "", at, at) if not IF.search(head) else None
    if word in ("be", "to be"):
        sure = word == "to be" or re.search(r"(?i)\b(?:will|shall|would)\s+(?:\w+\s+)?$", head)
        return Hit("new", "", at, at) if sure and not re.search(r"(?i)\btitles?\s+(?:\w+\s+){0,2}$", head) and not IF.search(head) else None
    verbs = list(VERB.finditer(head))
    if not verbs or len(head) - verbs[-1].end() > 220 or word in ("to", "into") and not TO_OFFICE.search(head):
        return None
    v = verbs[-1]
    kind, before = v.lastgroup, head[:v.start()]
    if re.match(r"(?i)(?:succeed|replac)ed$", v.group(0)) and re.search(r"(?i)\b(?:be|been|is|was|were)\s+$", before):
        kind = "go"                                  # "will be succeeded as Chief Financial Officer by Jane Doe"
    if kind == "new" and (re.search(r"(?i)\bcurrent\s+$", head) or re.search(r"(?i)\b(?:successor|previously|agrees)\s+$", before) or re.match(r"(?i)\s+the\s+(?:level|scope)\s+of\b", head[v.end():])):
        return None                                  # "upon the date her successor assumes the position", "agrees to serve", "elevated the level of his role"
    if re.search(r"(?i)\bseparat\w+\s+the\s+$", head):
        return None                                  # "separated the positions of Chief Executive Officer and Chair"
    if kind == "go" and re.search(r"(?i)\bupon\s+$", before):
        return None                                  # "awards vest upon termination of his employment as ..."
    if kind == "go" and re.search(r"(?i)\b(?:opportunit\w+|pursu\w+|accept\w*)\b", head[v.end():]):
        return None                                  # she leaves for that office
    if word in ("to", "into") and DUTIES.search(before):
        return None                                  # "certain responsibilities will transition to the Chief Financial Officer"
    if kind == "same" and TELLS_WHO.search(before):
        return False
    if kind == "same" or IF.search(before[-160:]) or PAST.search(head[:v.end()][-150:]) or kind == "new" and KEEP.search(before) or STAYS.search(before):
        return None
    if kind == "go" and at > foreign and not re.search(r"(?i)\b(?:company|corporation|registrant|our)\b", link.group(0) + post[:40]) and not any(us.means(t) for t in re.findall(r"^\s+of\s+(?:the\s+)?" + PROPER, post)):
        return None                                  # she left the other company of this sentence
    joined = v.group(0).lower().startswith("join") and re.match(r"\s+(?:the\s+)?" + PROPER, head[v.end():])
    if joined and not OURS.match(joined.group(1)) and not us.means(joined.group(1)):
        return None
    who = person(head, v, us)
    return None if kind == "new" and same_person(who, held) else Hit(kind, who, at, at - len(seg) + v.start())


OTHER_ROLE = re.compile(r"(?i)(?:\s+(?:of|for)\s+(?:the\s+)?[\w&.'-]+(?:\s+[\w&.'-]+){0,4}?)?\s*(?:\([^)]*\)\s*)?(?:\s+and\s+(?:\w+\s+){0,8}?\w+\s*)?,\s+(?:(?:" + NAME + r",?\s+)?as\b(?!\s+(?:well|of|previously|disclosed|described)\b)"
                        r"|(?:" + NAME + AGE + r",\s+)?(?:to\s+(?:the|its|our)\s+board|as\s+(?:an?\s+)?(?:\w+\s+)?(?:director|member)|to\s+(?:also\s+)?(?:serve|act|be)\b))"
                        r"|(?:-elect)?\s+" + NAME + r"(?:,\s+(?:age[d]?\s+)?\d\d)?,?\s+(?:to\s+(?:the|its|our)\s+board|to\s+(?:also\s+)?(?:serve|act|be)\b|to\s+the\s+(?:\w+\s+)?(?:role|position|office)\b|as\b(?!\s+(?:well|of|previously|disclosed|described)\b))")      # "appointed Jane Doe, Chief Financial Officer, as a director"


NO_ONE = re.compile(r"(?i)(?:appoint(?:s|ing)?|nam(?:e|es|ing)|elect(?:s|ing)?|hir(?:e|es|ing)|select(?:s|ing)?|designat(?:e|es|ing))\s+(?:(?:an?|the|its|our|their|any)\s+|(?:the\s+)?[\w.&'-]+'s?\s+)?(?:\w+\s+)?(?:new|next|permanent|successor|replacement|long-term|full-time)\b")


def by_direct(seg, post, at, d, us, held):
    """"named Jane Doe Chief Financial Officer"."""
    if NO_ONE.match(d.group(0)) and not re.match(r"(?:\s*" + BRACKET + r")?,?\s+" + NAME, post):
        return None                                  # "upon the date the Board appoints a permanent Chief Financial Officer"
    before = seg[:d.start()]
    if IF.search(before[-160:]) or re.search(r"(?i)\bgood\s+reason\b", before) or PAST.search(seg[:d.start() + 12][-150:]) or KEEP.search(before) or OTHER_ROLE.match(post):
        return None
    who = person(seg, re.compile(r"\w+").match(seg, d.start()), us)
    return None if same_person(who, held) else Hit("new", who, at, at - len(seg) + d.start())


EXIT_OF = re.compile(r"(?i)\b(?:retirement|resignation|departure|termination|separation|passing|death|removal)\s+(?:of|from)\s+$|\b(?:succeed(?:s|ed|ing)?|replac(?:e|es|ed|ing)|successor\s+to)\s+$")
EXIT_FROM = re.compile(r"(?i)\b(?:retirement|resignation|departure|termination|passing|death|removal|planning\s+for\s+the\s+succession)\s+(?:of|from)\s*$")
TOLD_TO = re.compile(r"(?i)\b(?:notified|informed|advised|told|notice\s+to|submitted\s+to|delivered\s+to|with)\s+$")       # the one who is told, not the one who goes


PAY_OF = re.compile(r"(?i)\b(?:salary|salaries|compensation|bonus|awards?|grants?|opportunity|incentives?)\s+(?:of|for|to)\s+$")
WHAT = re.compile(r"(?i)\s*(?:(?:down|from|as|of|being|be|serving|his|her|their|the|roles?|positions?|offices?|titles?|duties|and|also|current|additional)\s+){0,8}" + LIST + "$")
THOSE = re.compile(r"(?i)\s*in\s+(?:those|these|that|this|such)\s+(?:\w+\s+){0,2}(?:roles?|positions?|capacit\w+)\b")


def another_post(verb, rest, told, k):
    """Is it another post that is left: "Jane Doe, our Chief Executive Officer, will step down as interim Chief Financial Officer"?"""
    if (OTHER_POST.match(rest) or re.search(r"(?i)\b(?:be|being|hold\w*)$", verb) and OTHER_POST.match(" as" + rest)) and not OFFICE.search(rest[:110]):
        return True
    part = re.split(r"[,;]", rest)[0][:160]
    named = list(OFFICE.finditer(part))
    return bool(named and all(office(m) != k for m in named) and WHAT.match(part[:named[0].start()]) or THOSE.match(rest) and re.search(r"(?i)\bserv\w+\s+as\b", told))


def by_holder(x, k, seg, pre, post, at):
    """"Jane Doe, the Company's Chief Financial Officer, will retire", "the retirement of our Chief Financial Officer, Jane Doe"."""
    w = HOLDER.search(seg)
    f = FRONT.search(seg) if not w and re.match(r",?\s+" + NAME, post) else None
    if not w and not f:
        return None
    if f and (IF.search(seg) or re.search(r"(?i)\b(?:permanent|new|next|successor|long-term)\s+$", seg)):
        return None                                  # "Upon the commencement of employment of the permanent Chief Executive Officer, Mr. Doe will cease ..."
    front, who = seg[:(w or f).start()], Name(w.group("name") if w else re.match(r",?\s+(" + NAME + ")", post).group(1))
    if (EXIT_OF.search(front) if w else EXIT_FROM.search(seg[:f.start() + 5])) and not IF.search(front) and not re.match(r"[^.;]{0,60}?,\s+who\s+(?:\w+\s+){0,4}(?:serv\w+|held|act\w*)", post) \
            and not re.search(r"(?i)\b(?:principal|chief)\s+accounting\s+officer\b", front):
        return Hit("go", who, at, at)
    if TOLD_TO.search(front) or PAY_OF.search(front):
        return None
    whole, post = post, re.split(r";|\bwhose\b|\u2022|\u25cf", post)[0]
    for g in LEAVES.finditer(post[:280]):
        rest = post[g.end():]
        if g.group(0).startswith("Separation") and re.search(r"\bthe\s+$", post[:g.start()]):
            continue                                 # of the company into two
        if IF.search(post[:g.start()]) or any(n not in (w.group(0) if w else post[:60]) for n in re.findall(r"\b(?:Mr|Ms|Mrs|Dr)\.\s+([A-Z][\w'-]+)", post[:g.start()])):
            return None                              # someone else leaves
        other = re.match(r"\s+(?:of|from)\s+(" + NAME + ")", rest)
        if not another_post(g.group(0), rest, post[:g.start()], k) and not (other and other.group(1).split()[-1] not in x[:at]):
            return Hit("go", who, at, len(x) - len(whole) + g.start())
    return None


VICE = re.compile(r"(?i)\bvice\s+president\b(?:\s+of\s+(?:the\s+)?" + PROPER + r")?[\s,]+(?:(?:and|&)\s+)?" + TITLES + "$")


def hits(x, us, year, held):
    """Every change of an office in this sentence: [(office, Hit)]. A change dated before this year is old. held: who holds them (holders)."""
    kept, out, y = holders(x, us, held), [], x
    for p in (STAY, CLAUSE, QUOTED, CAREER):
        y = blank(p, y)
    foreign = min((m.start() for m in OFFICE.finditer(x) if re.match(r"\s+(?:of|at|for)\s+(?:the\s+)?" + PROPER, x[m.end():]) and not own(x[m.end():], us)
                   and not re.match(r"[^,.;]{0,80}\b(?i:business|division|segment|unit|region)\b", x[m.end():])), default=len(x))
    for m in OFFICE.finditer(y):
        k, at, pre, post = office(m), m.start(), y[:m.start()], y[m.end():]
        if not own(post, us) or NOT_HERS.search(pre) or NO_OFFICE.match(post):
            continue
        if re.search(r"(?i)\b(?:designation|appointment)\s+as\s+(?:\w+\s+){0,3}$", pre) and re.match(r"(?i)[^;]{0,160}\b(?:will|shall)\s+(?:cease|end|terminate|expire)\b", post):
            continue                                 # an office for the time being that ends with a sentence about the lasting one next to it
        search = re.match(r"\s+while\s+(?:the\s+)?" + PROPER + r"\s+(?:undertakes|conducts|searches|seeks)\b", post)
        if search and not OURS.match(search.group(1)) and not us.means(search.group(1)):
            continue                                 # another company's
        unit = re.search(r"((?:" + WORD + r"\s+(?:&\s+)?){1,5})$", pre)              # "Commercial Banking CEO"
        if unit and UNITS.search(unit.group(1)) and not us.means(unit.group(1)) and not re.search(r"(?i)\b(?:president|chief|officer|director|chair\w*|company|corporation|bank|trust)\b", unit.group(1)):
            continue
        if unit and not us.means(unit.group(1)) and re.search(r"\b" + re.escape(unit.group(1).strip()) + r"\s+(?:business|brand|division|segment|unit)\b", x):
            continue                                 # "the Pizza Hut business ... Pizza Hut CEO"
        if unit and re.search(r"\bthe\s+$", pre[:unit.start(1)]) and not us.means(unit.group(1)) and not OURS.match(unit.group(1)) and not re.search(r"(?i)\b" + TITLE + r"\b|'", unit.group(1)):
            continue                                 # "the Square Chief Executive Officer of Block"
        if k == "ceo" and VICE.search(pre) and not for_now(x, at):
            continue                                 # a vice president leads a unit
        old = YEAR.match(post)
        if old and int(old.group(1)) < year:
            continue
        seg = re.split(r";|\bwhose\b|\u2022|\u25cf", pre)[-1]
        link, direct = LINK.search(seg), DIRECT.search(seg)
        hit = by_link(seg, post, at, link, us, held[k], foreign) if link else False
        if hit is False:
            hit = by_direct(seg, post, at, direct, us, held[k]) if direct else by_holder(x, k, seg, pre, post, at)
        if hit and not (hit.kind == "new" and k in kept) and not (hit.kind == "go" and for_now(x, at) and LASTING.search(x)):      # an interim chief goes once a lasting one is found
            out.append((k, hit))
    return out


# ------------------------------------------------------------------ one filing
STARTS_WITH = re.compile(r"(?i)^.{0,260}?\bcompensatory\s+arrangements\s+of\s+certain\s+officers\.?\s*")       # the item's own title
LETTER = re.compile(r"^\W*(?:\(?\s?\w{1,3}\s?\)[\s.,:\u2013\u2014-]*(?:(?:and|&)\s+)?)+(?=[\"A-Z])|^\d{1,2}\.\s*(?=[A-Z])")      # "(b) On May 1", "(b), (c) and (d) Effective", "1. Jane Doe"
SAYS = re.compile(r"(?i)\s*(?:(?:(?:to\s+)?(?:serv(?:e|ing)|act(?:ing)?|be|continue)|also|currently|(?:in\s+)?(?:his|her|the|their)\s+(?:\w+\s+)?(?:roles?|positions?|capacity)|as|both|jointly)\s+)*" + LIST + "$")


def pieces(words):
    """The item's sentences. "... Item 401(b) of Regulation S-K. On May 1 ..." is two."""
    return [s for x in ct.sentences(words) for s in re.split(r"(?<=\bS-K\.)\s+(?=[A-Z])", x)]


def tidy(s):
    """A sentence as it is read and quoted: one line, without the item's title, a paragraph letter or a bullet before it."""
    x = STARTS_WITH.sub("", re.sub(r"\s+", " ", s).strip())
    x = re.sub(r"^\W+(?=[A-Z\"(])", "", LETTER.sub("", x))
    return re.sub(r'\((the\s+)?"\s*([^"()]{1,60}?)\s*"\)', r'(\1"\2")', x)


OLD_NEWS = re.compile(r"(?i)\bpreviously[\s-]+" + TOLD + r"\s+(?:appointment|election|promotion|hiring|succession)\b")


def told_before(x, k, at):
    """Does the sentence itself say that this change was told before? Its side clauses do not count ("In connection with the previously
    announced retirement of ...,"), unless they name the new one of the same office."""
    if RETOLD.search(blank(CLAUSE, x)[:at]) or RETOLD_AFTER.search(x[OFFICE.search(x, at).end():]):
        return True
    return any(o and office(o) == k for o in (OFFICE.search(x[:at], m.end()) for m in OLD_NEWS.finditer(x[:at])))


def dated_old(x, filed, at=None):
    """Does the sentence date the change weeks before the filing? "On July 23, 2026, the Company announced ..." in a filing of August 20."""
    age = []
    for m in DAY.finditer(x):
        try:
            age.append(((dt.date.fromisoformat(filed) - dt.date(int(m.group(3)), MONTHS.split("|").index(m.group(1)) + 1, int(m.group(2)))).days, m.start()))
        except ValueError:                           # "June 31, 2026"
            continue
    if not age or age[0][0] < WEEKS:
        return False
    if at is not None and any(a >= WEEKS and s > at and re.search(r"(?i)\b(?:was|were)\s+(?:\w+\s+)?" + TOLD + r"\b[^,;]{0,60}\bon\s+$", x[at:s]) and not re.search(r"(?i)\b(?:whose|who|which)\b", x[at:s]) for a, s in age):
        return True                                  # "whose promotion to Chief Executive Officer was announced on November 14"
    first = re.match(r"(?i)\W*(?:(?:also|further|in\s+addition),?\s+)?(?:(?:on|effective|as\s+of)\s+){1,2}$", x[:age[0][1]])
    if first and re.match(r"\w+\s+\d+,\s+\d+,?\s+[^;]{0,200}?\b(?:announced|reported|disclosed|issued\s+a\s+press\s+release|advised|notified|informed)\b", x[age[0][1]:]):
        return True
    return min(a for a, _ in age) >= WEEKS and bool(first or not re.search(r"(?i)\b(?:will|shall|would|to\s+be|expect\w*|intend\w*|plans?)\b", x))


def told_next(sen, i, x, v, filed):
    """Does this sentence only go on with an old one? "As previously disclosed, Mr. Doe took a leave. In the interim, ...", "On April 2, the Company
    announced that Ms. Doe will join in May. Ms. Doe will become Chief Financial Officer on ..." """
    if not i or v.kind != "new":
        return False
    last = tidy(sen[i - 1])
    if re.match(r"(?i)\W*in\s+the\s+interim\b", x) and RETOLD.search(last):
        return True
    return bool(v.who and re.match(r"(?:Mr|Ms|Mrs|Dr)\.\s+" + re.escape(v.who) + r"\b", x) and re.search(r"\b" + re.escape(v.who) + r"\b", last) and re.search(r"(?i)\bannounced\b", last) and dated_old(last, filed))


def for_now(x, at):
    """Is it the office for the time being? The permanent one that follows is news again."""
    return bool(FOR_NOW.search(x[max(0, at - 90):at] + re.split(r"(?i)[.;]|\b(?:until|who|after|while)\b", x[at:])[0][:120]))


TERMS = re.compile(r"(?i)^\W*the\s+(?:[\w.&'-]+\s+){0,6}?(?:agreement|letter|contract)\s+(?:also\s+|further\s+)?(?:provides|states|specifies)\b[^;]{0,120}?\b(?:will|shall|to)\s+(?:continue\s+to\s+)?serve\b")


def terms(x, v, sen):
    """Only the terms of an agreement with the one who holds the office? "The Doe Employment Agreement provides that Ms. Doe will serve as Chief Executive Officer." """
    return v.kind == "new" and bool(TERMS.search(x) or re.search(r"(?i)\bemployment\s+agreement\b[^;]{0,160}\bto\s+serve\s+as\b", x[:v.at]) and any(re.search(r"(?i)\b(?:existing|current|prior|previous)\s+employment\s+agreement\b", z) for z in sen))


def keeps(sen, k, who, x, us, filed):
    """Does the filing say elsewhere that this person holds the office already ("Mr. Doe has served as Chief Financial Officer since 2016")?"""
    if any(office(o) == k and (re.search(r"(?i)\b(?:interim|acting)\s+$", x[:o.start()]) or re.match(r"(?i)[^.;]{0,70}\b(?:interim|acting)\W+(?:basis|capacity|role)\b", x[o.end():])) for o in OFFICE.finditer(x)):
        return False                                 # until now only for the time being
    for z in sen:
        q = re.search(r"\b(?:Mr|Ms|Mrs|Dr)\.\s+" + re.escape(who) + r"\b(?:,[^,]{0,30},)?\s+(?P<verb>is\s+(?:currently\s+)?|currently\s+serves\s+as|has\s+(?:been|served\s+as)|(?:previously\s+)?serve[sd]\s+as|joined\s+(?:(?i:the\s+company)|" + WORD + r")\s+in\s+(?:\w+\s+)?(?!" + filed[:4] + r")\d{4}\s+as|(?:will\s+)?(?:continue|remain)s?)\b(?P<rest>[^.;]{0,160})", z)
        o = q and OFFICE.search(q.group("rest"))
        if not o or office(o) != k or re.search(r"(?i)\b(?:following|upon|after|with|as\s+a\s+result\s+of)\s+(?:the|his|her|such|this)\s+(?:\w+\s+)?(?:appointment|promotion|election|transition)", z[:q.start()]):
            continue
        words, before, after = q.group("rest"), q.group("rest")[:o.start()], q.group("rest")[o.end():]
        if re.match(r"(?i)(?:previously\s+)?serve[sd]", q.group("verb")) and (re.search(r"\b(?:19|20)\d\d\b", words + z[q.end():]) or re.search(r"(?i)\b(?:interim|acting)\b", x)):
            continue                                 # an office of the past
        if NOT_HERS.search(before) or not SAYS.match(before) or re.search(r"(?i)interim|acting|former|appointed|join|expected", before) or re.search(r"(?i)\bsince\s+(?:\w+\s+)?(?:\d+,\s+)?" + filed[:4], words):
            continue
        if own(after + z[q.end():q.end() + 60], us) and (
                re.search(r"(?i)(?:\bcompany's|\bour|\bits)\s+(?:\w+\W+){0,8}$", before) or any(us.means(t) for t in re.findall(r"\b(?:of|for|at)\s+(?:the\s+)?" + PROPER, after))
                or re.search(r"(?i)\bof\s+the\s+company\b|^\s*(?:\([^)]*\)\s*)?(?:since|from|until|$)", after)):
            return True
    return False


def find(sen, name, tickers=(), filed="2026-12-31", former=()):
    """The sentences in which the company's own chief executive or finance chief comes or goes: [(number, sentence, {office: Hit}, the offices of
    which this was told before)]. Once an office's change is told as old, what the filing says of it later is old, too."""
    sen = sen[:DEPTH]
    us, held, out, all_told, olds, year = Company(names_then(name, former, filed), tickers, sen), {k: set() for k in KINDS}, [], False, {}, int(filed[:4]) - (filed[5:7] == "01")
    for i, s in enumerate(sen):
        x = tidy(s)
        all_told = all_told or bool(ALL_TOLD.search(x))
        years = [int(z) for z in re.findall(r"\b((?:19|20)\d\d)\b", re.sub(r",\s+who\s+has\s+(?:served|been)\b[^,;]*,", ",", x))]
        if len(x) < 50 or SKIP.search(x) or ct.heading(x) or ct.titled(x) or SEVERANCE.search(x[:400]) or years and max(years) < year:
            continue
        h, old, seen = {}, set(), set()
        for k, v in hits(x, us, year, held):
            now, first = (k, v.kind, for_now(x, v.at)), k not in seen
            told = (all_told or now in olds or told_before(x, k, v.at) or dated_old(x, filed, v.at) or told_next(sen, i, x, v, filed)
                    or v.kind == "go" and (k, "new", False) in olds and not same_person(v.who, [olds[k, "new", False]]))      # the successor was told before, so was this
            seen.add(k)
            if told:
                olds.setdefault(now, v.who)
            if first and not terms(x, v, sen) and not (v.kind == "new" and v.who and len(firsts(sen, v.who)) < 2 and keeps(sen, k, v.who, x, us, filed)):
                h[k] = v
                old |= {k} if told else set()
        if h:
            out.append((i, x, h, old))
    return out


def shown(x, v):
    """The sentence as the page quotes it. Of a long one the start is shown and then the part with the office, or the part from the verb to the
    office when the verb would be lost otherwise."""
    end = OFFICE.search(x, v.at).end()
    q = ct.cut(x, re.escape(x[max(0, v.at - 40):end]))
    a = x.rfind(" ", 0, max(1, min(v.verb, v.at) - 25)) + 1
    must = x[a:max(end, v.verb + 12)]
    if " \u2026" not in q or must in q or len(must) > ct.LIMIT - ct.START - 20:
        return q
    head = x[:ct.START].rsplit(" ", 1)[0].rstrip(" ,;:(")
    part = x[a:a + ct.LIMIT - len(head) - 3]
    return head + " \u2026 " + (part if a + len(part) >= len(x) else part.rsplit(" ", 1)[0].rstrip(" ,;:(") + " \u2026")


def changes(sen, name, tickers=(), filed="2026-12-31", former=()):
    """{office: the first sentence that tells its change as news, as the page quotes it}"""
    out = {}
    for _, x, h, old in find(sen, name, tickers, filed, former):
        for k, v in h.items():
            if k not in old:
                out.setdefault(k, shown(x, v))
    return out


def reading(form, co, raw, filed=""):
    """What one 8-K says. Stored once in research/company/officers/, never read again. co: the company's name, tickers and former names."""
    return changes(pieces(ct.flat(ct.body(ct.clean(raw), ITEM) or "")), co["name"], co["tickers"], filed, co["former"])


# ------------------------------------------------------------------ self-test
NEWS = [    # (what is found, the sentence); the company is Acme Corporation, once Roadrunner Inc, and the filing is of June 2026
    ("cfo new Doe", "On June 5, 2026, the Board of Directors of Acme Corporation (the \"Company\") appointed Jane Doe as the Company's Chief Financial Officer, effective July 1, 2026."),
    ("cfo new Doe", "Jane Doe, age 51, joined Acme as Executive Vice President and Chief Financial Officer on June 8, 2026, as the company announced that day."),
    ("ceo new Doe", "On June 5, 2026, the Board named Jane Doe Interim Chief Executive Officer of the Company, effective immediately."),
    ("ceo new Doe", "The Board promoted Jane Doe to President and Chief Executive Officer of Acme, effective as of the close of business on June 8, 2026."),
    ("cfo new Doe", "Effective June 8, 2026, Jane Doe will also serve as the Company's principal financial officer until a permanent successor is found."),
    ("cfo go", "On June 5, 2026, John Smith notified the Company of his decision to resign from his position as Chief Financial Officer, effective June 30, 2026."),
    ("ceo go Major", "On June 5, 2026, Mary Major, the Company's Chief Executive Officer, informed the Board that she will retire on December 31, 2026."),
    ("ceo go Smith", "Effective June 30, 2026, our Chief Executive Officer, John Smith, stepped down and left the Board."),
    ("cfo go Smith", "The Company announced the departure of John Smith, its Chief Financial Officer, effective June 30, 2026, after eleven years."),
    ("cfo new Doe", "On June 8, 2026, Jane Doe began service as the Company's Chief Financial Officer and joined the management committee."),
    ("ceo new Smith", "On June 8, 2026, the Board reinstated John Smith as the Company's President and Chief Executive Officer, effective immediately."),
    ("ceo new Doe", "On June 5, 2026, the Board appointed the Chief Financial Officer, Jane Doe, age 51, to serve as interim Chief Executive Officer of the Company."),
    ("ceo new Doe, cfo go Roe", "The Board appointed Jane Doe as Chief Executive Officer of the Company; John Roe will cease to serve as Chief Financial Officer on June 30, 2026."),
    ("ceo new", "Effective June 8, 2026, Ms. Major will return from her leave of absence and resume her duties as Chief Executive Officer of the Company."),
    ("cfo go", "On June 5, 2026, the Company and John Smith agreed that he will cease to be the Company's Chief Financial Officer on June 30, 2026."),
    ("cfo go", "On June 5, 2026, the Company and John Smith agreed that he will conclude his role as the Company's Interim Chief Financial Officer on June 30, 2026."),
    ("cfo go Major", "Ms. Major will be succeeded as Treasurer and Principal Financial Officer of the Company by John Roe, effective July 1, 2026."),
    ("ceo new Doe", "Jane Doe, previously the interim Chief Executive Officer of Acme, has been appointed as Chief Executive Officer of the Company, effective June 8, 2026."),
    ("ceo new Doe", "On June 5, 2026, Jane Doe, who has served as a member of our Board since 2017, was appointed as Co-Chief Executive Officer of the Company."),
]
NONE = [    # what looks like it and is not
    "On June 5, 2026, the Board elected Jane Doe, the Chief Financial Officer of Globex Inc., as a director of the Company until the next annual meeting.",
    "Ms. Doe was appointed as Chief Executive Officer of Globex Inc. in January 2026 and is a member of the audit committee of Initech Corp.",
    "Ms. Doe resigned as Globex's Chief Financial Officer in March 2026 and has been a private investor since that time.",
    "On June 5, 2026, the Company appointed Jane Doe as Chief Executive Officer of its retail business, which has 400 stores.",
    "On June 5, 2026, Jane Doe was named Commercial Banking CEO and will report to the head of the bank's lending business.",
    "The Committee approved an award to Jane Doe, the Company's Chief Financial Officer, that vests in 2029 or upon her retirement.",
    "If John Smith ceases to serve as Chief Executive Officer before June 2028, he forfeits the shares that have not vested.",
    "John Smith, the Company's Chief Executive Officer, will retire as Chairman of the Board on June 30, 2026, after the annual meeting.",
    "On June 5, 2026, John Smith, who serves as the Company's Chief Financial Officer, was appointed President and Chief Financial Officer.",
    "From July 1, 2026, Mary Major will serve as a senior advisor to the Chief Executive Officer until the end of the year 2026.",
    "Mr. Smith was appointed as Chief Financial Officer in 2019 and has led the finance organization of the Company for seven years.",
    "Mr. Smith will continue to serve as Chief Executive Officer while the Board looks for more directors with experience in retail.",
    "\"Good Reason\" means a material cut of base salary, or that Ms. Doe is no longer the Chief Financial Officer of the Company.",
    "The awards vest in full upon termination of his employment as Chief Executive Officer of the Company other than for cause.",
    "Upon the appointment of a permanent Chief Executive Officer, Ms. Doe will cease to serve as Interim Chief Executive Officer and will stay as a director.",
    "Under the letter agreement, Ms. Doe will serve as the Company's Chief Financial Officer and will receive a base salary of $700,000.",
    "Certain responsibilities of the retiring controller will transition to the Chief Financial Officer, who has led the finance team since 2019.",
    "Mary Major has been appointed as the Chief Executive Officer and President of Globex Gas Company, a subsidiary of Acme, effective July 1, 2026.",
    "Jane Doe has been appointed as Chief Executive Officer of the Company's Digital platform, effective June 8, 2026.",
    "John Roe, who led the Taco Town business of Acme, resigned from his position as Taco Town CEO, effective June 8, 2026.",
    "As of June 8, 2026, Mr. Roe temporarily assumed the role of Chief Executive Officer while Globex Metals undertakes a search for a permanent one.",
    "On June 8, 2026, John Smith commenced service as Strategic CEO Advisor of the Company and left the Board of Directors.",
    "The Board ended the duties given for the time of the leave, and Mr. Roe's designation as interim principal executive officer will cease as of June 8, 2026.",
    "Mr. Smith left Acme to pursue another opportunity as Chief Financial Officer of a company that is not a competitor.",
    "Mr. Smith will continue to also serve as the Company's Chief Financial Officer after June 8, 2026, when his new office begins.",
    "On June 5, 2026, John Roe resigned as the chief executive officer and chief investment officer of Globex Management LLC, which the Company sold.",
    "Ms. Doe joins on June 8, 2026 and will become chief executive officer and chairman of the board of directors of the spun-off company.",
    "On June 5, 2026, the Board separated the positions of Chief Executive Officer and President of Acme, with John Smith continuing as before.",
    "On June 5, 2026, the Board elevated the level of John Smith's role as Chief Financial Officer and Treasurer of the Company and its subsidiaries.",
    "John Smith and John Roe, previously appointed as the Chief Financial Officer and the Treasurer of the Company, are continuing in these positions.",
    "Effective June 8, 2026, John Smith has been appointed President and Chief Financial Officer of Acme from his prior position as Chief Operating Officer and Chief Financial Officer.",
    "Effective June 8, 2026, Jane Doe will assume the position of Chief Executive Officer, Recruitment Process Outsourcing.",
    "Jane Doe, the Taco Town Chief Executive Officer of Acme Corporation, will depart the Company effective June 30, 2026.",
    "Jane Doe, an Executive Vice President of the Company and Chief Executive Officer and Managing Director of Acme Europe, will resign from these positions.",
    "In connection with the Separation, the Committee approved an increase in the annual salary of Mary Major, Chief Executive Officer of Acme, as of the closing of the Separation.",
    "The Major Employment Agreement provides that Ms. Major will serve as the Company's Chief Executive Officer and sets out her pay.",
    "As a result, Mary Major, the President and Chief Executive Officer of Acme, will become the sole principal executive officer of Acme.",
    "On June 5, 2026, the Company approved an employment agreement under which Ms. Major agrees to serve as Chief Executive Officer of the Company.",
]
OLD = [     # a change that the sentence itself calls old, or dates weeks before the filing
    "As previously disclosed, John Smith will retire as Chief Executive Officer of the Company on June 30, 2026.",
    "On April 2, 2026, John Smith, the Company's Chief Executive Officer, notified the Company that he will retire on December 31, 2026.",
    "Mr. Roe will succeed Jane Doe, whose promotion to Chief Executive Officer of the Company was announced by the Company on March 14, 2026.",
    "Ms. Doe starts in March 2027, effective with John Roe's transition to the role of Chief Executive Officer, as detailed in the Company's Current Report on Form 8-K filed on May 27, 2026.",
    "In accordance with the announcement previously made by Acme, John Smith will retire as Chief Executive Officer of the Company on June 30, 2026.",
]


def selftest():
    us = ("ACME CORP /DE/", ["ACM"], "2026-06-10", [["ROADRUNNER INC", "2026-01-15"], ["TACO TOWN INC", "2019-05-01"]])
    said = lambda *sen: [", ".join(f"{k} {v.kind} {v.who}".strip() for k, v in sorted(h.items()) if k not in old) for _, _, h, old in find(list(sen), *us)]
    for want, x in NEWS:
        assert said(x) == [want], (want, said(x), x)
    for x in NONE:
        assert not any(said(x)), (said(x), x)
    # what the filing itself calls old is no news, nor is what it says of the same change later on; the permanent one after an interim one is
    for x in OLD:
        assert not any(said(x)) and len(said(x)) == 1, (said(x), x)
    old, again = OLD[0], "The Company and Mr. Smith agreed on June 5, 2026 that he will retire as Chief Executive Officer on June 30, 2026."
    assert not any(said(old, again)) and len(said(old, again)) == 2 and said(again) == ["ceo go"], said(again)
    assert said("As previously announced, Jane Doe was appointed as Interim Chief Executive Officer of the Company in May 2026.", "On June 5, 2026, the Board appointed Jane Doe as Chief Executive Officer of the Company.")[-1] == "ceo new Doe"
    # nor is the going of the one whose successor was told before, a new date for it, or who stands in for the time being; a new going is
    new = "As previously disclosed, the Board appointed Jane Doe as Chief Financial Officer of the Company on April 28, 2026."
    assert not any(said(new, "John Smith's retirement as the Company's Chief Financial Officer will be effective June 29, 2026."))
    assert said(new, "On June 5, 2026, Ms. Doe resigned as Chief Financial Officer of the Company for personal reasons.")[-1] == "cfo go Doe"
    assert not any(said("On April 2, 2026, the Company announced that Jane Doe will join the Company in May 2026.", "Ms. Doe will become the Company's Chief Financial Officer, effective June 15, 2026."))
    assert not any(said("As previously disclosed, Mr. Smith took a leave of absence on May 4, 2026.", "In the interim, Jane Doe assumed the duties of Chief Executive Officer of the Company."))
    assert said("In connection with the previously announced retirement of John Smith, on June 5, 2026 the Board appointed Jane Doe as Chief Executive Officer.") == ["ceo new Doe"]
    # she holds the office already, says another sentence; a son is not his father
    more = "On June 5, 2026, the Board appointed Ms. Doe as President and Chief Financial Officer of the Company."
    assert not any(said(more, "Ms. Doe has served as the Company's Chief Financial Officer since 2019.")) and any(said(more, "Ms. Doe has served as Chief Financial Officer of Globex Inc. since 2019."))
    assert said("David Simon, our Chief Executive Officer, will chair the committee that looks after the change.", "On June 5, 2026, the Board appointed Eli Simon as Chief Executive Officer of the Company.") == ["ceo new Simon"]
    assert not any(said(more, "Ms. Doe joined the Company in March 2019 as Executive Vice President and Chief Financial Officer."))
    stays = "Ms. Doe will continue to serve as the Company's principal financial officer."
    assert not any(said(more, stays)) and any(said(more.replace("the Company.", "the Company, no longer on an interim basis."), stays))
    # a renewed agreement is no news, a first one is
    paper = "On June 5, 2026, the Company entered into an employment agreement with Jane Doe to serve as the Company's Chief Financial Officer."
    assert said(paper) == ["cfo new Doe"] and not any(said(paper, "Ms. Doe's existing employment agreement expires on June 30, 2026."))
    # a subsidiary, and the former parent, by the short names the filing gives them
    assert not any(said("Mr. Roe leads Roe Trust Company, a wholly-owned subsidiary of Acme (\"Roe Trust\").", "On June 5, 2026, Jane Doe was appointed as Chief Executive Officer of Roe Trust."))
    spin = ["Acme Corporation (\"Acme\") will spin off Acme Atlas Corporation (\"Atlas\") on June 30, 2026, and each will be listed.", "On June 5, 2026, Mr. Roe resigned as Chief Financial Officer of Acme.",
            "On June 5, 2026, Jane Doe was appointed as Chief Financial Officer of Atlas."]
    assert [sorted(h) for _, _, h, _ in find(spin, "ACME ATLAS CORP", [], us[2])] == [["cfo"]] and "Atlas" in changes(spin, "ACME ATLAS CORP", [], us[2])["cfo"]
    said_of = lambda name: [sorted(h) for _, _, h, _ in find(["John Smith, Chief Financial Officer of Acme Holding Company (AC Holdings) and its subsidiary, resigned on June 5, 2026.",
                                                               f"On June 5, 2026, the Board appointed Jane Doe as Chief Financial Officer of {name}."], "ACME HOLDING CO", [], us[2])]
    assert said_of("AC Holdings")[-1:] == [["cfo"]] and len(said_of("Globex Holdings")) < len(said_of("AC Holdings"))
    # the company by its short name, its ticker, its former name
    for a in ("Acme", "ACM", "Roadrunner Inc.", "the Bank"):
        assert said(f"On June 5, 2026, Jane Doe was appointed as Chief Financial Officer of {a}, effective July 1, 2026.") == ["cfo new Doe"], a
    # the quote: without a paragraph letter or the item's title, cut at a word, and with the office in it however long the sentence is
    far = "(b), (c) On June 5, 2026, " + "the Board, after a review of many weeks, " * 12 + "appointed Jane Doe as Chief Financial Officer of the Company, effective July 1, 2026."
    q = changes([far], *us)["cfo"]
    assert q.startswith("On June 5, 2026, the Board") and " … " in q and "Jane Doe as Chief Financial Officer" in q and len(q) <= ct.LIMIT + 2, q
    page = ("<p>Item 5.02 Departure of Directors or Certain Officers; Election of Directors; Appointment of Certain Officers; Compensatory Arrangements of Certain Officers.</p><p>(b) " + NEWS[6][1]
            + "</p><p>(c) " + NEWS[2][1] + "</p><p>Item 9.01 Exhibits</p>").encode()
    assert reading("8-K", {"name": us[0], "tickers": us[1], "former": us[3]}, page, us[2]) == {"ceo": NEWS[6][1]}
    print("company officers selftest passed:", len(NEWS), "changes,", len(NONE), "that are none,", len(OLD), "told before")


if __name__ == "__main__":
    if sys.argv[1:] != ["--selftest"]:
        sys.exit(__doc__)
    selftest()
