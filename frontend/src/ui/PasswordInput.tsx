import { useState, type InputHTMLAttributes } from 'react'
import { Icon } from './Icon'

type Props = Omit<InputHTMLAttributes<HTMLInputElement>, 'type'>

/**
 * Campo password con il pulsante per vedere ciò che si sta scrivendo. Il pulsante è fuori
 * dall'etichetta del campo (ha la sua), quindi `getByLabelText('Password')` trova sempre l'input.
 */
export function PasswordInput({ className = 'field', style, ...input }: Props) {
  const [visible, setVisible] = useState(false)
  return (
    <div style={{ position: 'relative' }}>
      <input
        {...input}
        type={visible ? 'text' : 'password'}
        className={className}
        autoCapitalize="none"
        autoCorrect="off"
        spellCheck={false}
        style={{ paddingRight: 48, ...style }}
      />
      <button
        type="button"
        className="iconbtn"
        aria-label={visible ? 'Nascondi la password' : 'Mostra la password'}
        aria-pressed={visible}
        aria-controls={input.id}
        disabled={input.disabled}
        onClick={() => setVisible((v) => !v)}
        style={{
          position: 'absolute',
          top: '50%',
          right: 2,
          transform: 'translateY(-50%)',
        }}
      >
        <Icon name={visible ? 'eyeOff' : 'eye'} size={18} />
      </button>
    </div>
  )
}
