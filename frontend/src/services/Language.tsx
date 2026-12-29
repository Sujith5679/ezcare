import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import { asLanguage, translate, type Language } from './translations'

const LanguageContext = createContext<{language:Language; choose:(language:Language)=>void; t:(label:string)=>string}>(
  {language:'en',choose:()=>{},t:label=>label},
)

export function LanguageProvider({children}:{children:ReactNode}) {
  const [language,choose] = useState<Language>(()=>asLanguage(localStorage.getItem('ezcare-language')))
  useEffect(() => {
    document.documentElement.lang = language
    localStorage.setItem('ezcare-language',language)
  }, [language])
  return <LanguageContext.Provider value={{language,choose,t:label=>translate(language,label)}}>{children}</LanguageContext.Provider>
}

export const useLanguage = () => useContext(LanguageContext)

export function LanguagePicker() {
  const {language,choose,t} = useLanguage()
  return <select className="language-picker" aria-label={t('Language')} value={language}
    onChange={event=>choose(asLanguage(event.target.value))}>
    <option value="en" lang="en">English</option><option value="hi" lang="hi">हिन्दी</option>
    <option value="ta" lang="ta">தமிழ்</option>
  </select>
}
