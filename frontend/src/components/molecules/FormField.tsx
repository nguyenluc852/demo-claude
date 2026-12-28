import type { ComponentPropsWithRef } from 'react'

import { Input } from '../atoms'

interface FormFieldProps extends ComponentPropsWithRef<'input'> {
  label: string
  name: string
}

export function FormField({ label, name, ...rest }: FormFieldProps) {
  return (
    <label className="field" htmlFor={name}>
      <span>{label}</span>
      <Input id={name} name={name} {...rest} />
    </label>
  )
}
